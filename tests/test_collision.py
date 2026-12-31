"""systems/collision + world/tilemap：AABB 判定、贴墙滑动、瓦片地形查询。"""

import pytest

from src.systems.collision import move_and_slide, overlap, translate, union
from src.world.tilemap import TileMap

TS = 32
SIZE = (20, 20)


def wall_map() -> TileMap:
    """10x10 草地，第 5 列是一堵竖墙（x = 160..192）。"""
    rows = ["".join("T" if x == 5 else "." for x in range(10)) for _ in range(10)]
    return TileMap(rows, TS, "T")


def river_map(width: int = 1) -> TileMap:
    """10x10 草地，第 5 列起是 width 列宽的竖直河流（1 列宽时 x = 160..192）。"""
    rows = ["".join("~" if 5 <= x < 5 + width else "." for x in range(10)) for _ in range(10)]
    return TileMap(rows, TS, "", "~")


class TestOverlap:
    def test_overlapping(self):
        assert overlap((0, 0, 10, 10), (5, 5, 10, 10))

    @pytest.mark.parametrize(
        "other", [(10, 0, 10, 10), (0, 10, 10, 10), (-10, 0, 10, 10), (0, -10, 10, 10)]
    )
    def test_touching_edges_is_not_overlap(self, other):
        assert not overlap((0, 0, 10, 10), other)

    def test_apart(self):
        assert not overlap((0, 0, 10, 10), (50, 50, 10, 10))


class TestRectOps:
    def test_translate(self):
        assert translate((10, 20, 30, 40), 5, -7) == (15, 13, 30, 40)

    def test_union_is_symmetric_bounding_box(self):
        a, b = (0, 0, 10, 10), (8, 5, 10, 20)
        assert union(a, b) == union(b, a) == (0, 0, 18, 25)

    def test_union_of_identical_rects(self):
        assert union((1, 2, 3, 4), (1, 2, 3, 4)) == (1, 2, 3, 4)


class TestTileMap:
    def test_out_of_bounds_is_solid(self):
        m = wall_map()
        assert m.is_solid(-1, 0)
        assert m.is_solid(10, 0)
        assert m.is_solid(0, 10)

    def test_exact_tile_edge_is_not_a_hit(self):
        m = wall_map()
        assert not m.rect_hits_solid((140, 100, 20, 20))  # 右边正好贴在 x=160
        assert m.rect_hits_solid((140.5, 100, 20, 20))  # 多出半像素即撞墙

    def test_float_noise_on_edge_is_tolerated(self):
        m = wall_map()
        assert not m.rect_hits_solid((140.00000000000003, 100, 20, 20))

    def test_negative_rect_hits_boundary(self):
        m = wall_map()
        assert m.rect_hits_solid((-0.5, 10, 20, 20))

    def test_to_pixels(self):
        assert wall_map().to_pixels((3, 10)) == (96, 320)


class TestGapTiles:
    def test_gap_is_neither_solid_nor_walkable(self):
        m = river_map()
        assert m.is_gap(5, 0) and not m.is_solid(5, 0) and not m.is_walkable(5, 0)
        assert not m.is_gap(4, 0) and m.is_walkable(4, 0)

    def test_out_of_bounds_is_not_walkable(self):
        m = river_map()
        assert not m.is_walkable(-1, 0) and not m.is_walkable(10, 0)

    def test_rect_hits_gap_only_when_really_overlapping(self):
        m = river_map()
        assert not m.rect_hits_gap((140, 100, 20, 20))  # 贴着河岸不算
        assert m.rect_hits_gap((140.5, 100, 20, 20))
        assert not m.rect_hits_gap((192, 100, 20, 20))  # 对岸

    def test_rect_on_walkable_needs_every_tile_flat(self):
        m = river_map()
        assert m.rect_on_walkable((140, 100, 20, 20))  # 左岸贴边
        assert not m.rect_on_walkable((140.5, 100, 20, 20))  # 多出半像素就压到河
        assert not m.rect_on_walkable((150, 100, 20, 20))  # 骑在河上
        assert not m.rect_on_walkable((178, 100, 20, 20))  # 左岸 + 河各一半
        assert m.rect_on_walkable((192, 100, 20, 20))  # 右岸

    def test_rect_on_walkable_rejects_solids_and_bounds(self):
        m = wall_map()
        assert m.rect_on_walkable((140, 100, 20, 20))
        assert not m.rect_on_walkable((140.5, 100, 20, 20))
        assert m.rect_on_walkable((0, 0, 20, 20))
        assert not m.rect_on_walkable((-0.5, 10, 20, 20))


class TestMoveAndSlide:
    def test_free_move_when_nothing_blocks(self):
        assert move_and_slide((100, 100), SIZE, (30, -20), lambda r: False) == (130, 80)

    def test_stops_flush_against_wall(self):
        x, y = move_and_slide((100, 100), SIZE, (100, 0), wall_map().rect_hits_solid)
        assert (x, y) == (140, 100)

    def test_slides_along_wall(self):
        x, y = move_and_slide((140, 100), SIZE, (50, 30), wall_map().rect_hits_solid)
        assert (x, y) == (140, 130)

    def test_cannot_leave_map(self):
        x, _ = move_and_slide((0, 100), SIZE, (-50, 0), wall_map().rect_hits_solid)
        assert x == 0

    def test_arbitrary_blocked_callback(self):
        """障碍不限于瓦片：任意 blocked 回调都生效（实体间碰撞走这里）。"""
        rock = (120, 100, 20, 20)
        x, y = move_and_slide((90, 100), SIZE, (100, 0), lambda r: overlap(r, rock))
        assert (x, y) == (100, 100)

    def test_flush_against_non_aligned_obstacle(self):
        """障碍不在整数像素上、且每帧位移带小数时，停下也要贴住障碍不留缝。"""
        rock = (123.4, 100, 20, 20)
        x, _ = move_and_slide((60, 100), SIZE, (3.333, 0), lambda r: overlap(r, rock))
        assert x == pytest.approx(63.333)  # 第一帧还差得远
        for _ in range(40):
            x, _ = move_and_slide((x, 100), SIZE, (3.333, 0), lambda r: overlap(r, rock))
        assert x == pytest.approx(103.4, abs=0.01)  # 123.4 - 20
