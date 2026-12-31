"""systems/combat：挥砍判定框生成与命中筛选。"""

from src.systems.combat import find_hits, jump_slash_box, slash_box

BODY = (100, 100, 20, 20)
TS = 32  # 与 settings.yaml 的 tile_size 一致


class Target:
    """鸭子类型：combat 只依赖 alive 与 rect。"""

    def __init__(self, rect, alive=True):
        self.rect, self.alive = rect, alive


def test_slash_box_right():
    assert slash_box(BODY, "right", 30, 40) == (120, 90, 30, 40)  # 右边缘 100+20


def test_slash_box_left():
    assert slash_box(BODY, "left", 30, 40) == (70, 90, 30, 40)


def test_slash_box_down():
    assert slash_box(BODY, "down", 30, 40) == (90, 120, 40, 30)


def test_slash_box_up():
    assert slash_box(BODY, "up", 30, 40) == (90, 70, 40, 30)


def test_slash_box_touches_but_never_overlaps_body():
    """判定框从身体边缘出发，四个方向都不该覆盖身体自身。"""
    for facing in ("up", "down", "left", "right"):
        assert not find_hits(slash_box(BODY, facing, 30, 40), [Target(BODY)])


def test_find_hits_keeps_only_alive_overlapping_targets():
    near = Target((125, 95, 20, 20))
    dead = Target((125, 95, 20, 20), alive=False)
    far = Target((300, 300, 20, 20))
    assert find_hits((130, 90, 30, 40), [near, dead, far]) == [near]


def test_find_hits_with_no_targets():
    assert find_hits((130, 90, 30, 40), []) == []


def test_jump_slash_box_covers_current_cell_plus_one_ahead():
    """空中斩判定区 = 当前格 + 跳跃方向一格，四向都要对。"""
    assert jump_slash_box((2, 2, 22, 26), "right", TS) == (0, 0, 64, 32)
    assert jump_slash_box((2, 2, 22, 26), "down", TS) == (0, 0, 32, 64)
    assert jump_slash_box((40, 2, 22, 26), "left", TS) == (0, 0, 64, 32)
    assert jump_slash_box((2, 36, 22, 26), "up", TS) == (0, 0, 32, 64)


def test_jump_slash_box_counts_straddled_cells_as_current():
    """身体骑在两格之间：覆盖到的格子都算当前格，再加跳跃方向一格。"""
    assert jump_slash_box((30, 2, 22, 26), "right", TS) == (0, 0, 96, 32)
    assert jump_slash_box((2, 30, 22, 26), "down", TS) == (0, 0, 32, 96)


def test_jump_slash_box_touching_edge_excludes_next_cell():
    """身体边缘刚好贴在格边界上：贴到的那格不算覆盖（与 TileMap 同一约定）。"""
    assert jump_slash_box((10, 2, 22, 26), "right", TS) == (0, 0, 64, 32)  # 右缘 x=32 只算第 0 格
    assert jump_slash_box((32, 2, 22, 26), "right", TS) == (32, 0, 64, 32)  # 左缘 x=32 从第 1 格起算
