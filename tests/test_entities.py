"""entities：玩家状态机（移动/挥砍/跳跃）与木桩怪受击/死亡（纯逻辑，不需要 pygame）。"""

import math

import pytest

from src.entities.enemy import Dummy
from src.entities.player import InputState, Player
from src.systems.combat import slash_box
from src.world.tilemap import TileMap

DT = 1 / 60
NO_BLOCK = lambda rect: False  # noqa: E731  无障碍
ALWAYS_JUMP = lambda path, landing: True  # noqa: E731  落点总是允许
NEVER_JUMP = lambda path, landing: False  # noqa: E731  落点总是拒绝

# 数值取整便于手算：速度 120 px/s -> 每帧 2px；攻击三阶段各 0.1s；跳 60px 用 0.2s（12 帧）
CFG = {
    "width": 20, "height": 20, "speed": 120, "attack_damage": 10,
    "attack_reach": 30, "attack_width": 40, "windup": 0.1, "active": 0.1, "recovery": 0.1,
    "jump_distance": 60, "jump_duration": 0.2, "jump_height": 10, "tile_size": 32,
}
DUMMY_CFG = {
    "width": 26, "height": 30, "hp": 25, "hit_flash": 0.1,
    "knockback_speed": 300, "knockback_time": 0.1, "death_linger": 0.5,
}


def run(p, inp, frames, can_jump=ALWAYS_JUMP):
    return [p.update(inp, DT, NO_BLOCK, can_jump) for _ in range(frames)]


def start_jump(p, inp=InputState(jump=True), can_jump=ALWAYS_JUMP):
    p.update(inp, DT, NO_BLOCK, can_jump)
    assert p.jumping


class TestPlayer:
    def test_starts_idle_facing_down(self):
        p = Player(CFG, 0, 0)
        assert p.facing == "down"
        assert not p.attacking and not p.jumping and not p.moving and p.slash_phase is None
        assert p.air_height == 0.0

    def test_walk_moves_at_speed_and_faces_direction(self):
        p = Player(CFG, 0, 0)
        p.update(InputState(move_x=1), DT, NO_BLOCK, ALWAYS_JUMP)
        assert p.x == pytest.approx(2.0) and p.y == 0
        assert p.facing == "right" and p.moving

    def test_diagonal_speed_is_normalized(self):
        p = Player(CFG, 0, 0)
        p.update(InputState(move_x=1, move_y=1), DT, NO_BLOCK, ALWAYS_JUMP)
        assert math.hypot(p.x, p.y) == pytest.approx(2.0)

    def test_diagonal_keeps_current_facing(self):
        p = Player(CFG, 0, 0)
        p.update(InputState(move_x=1), DT, NO_BLOCK, ALWAYS_JUMP)
        p.update(InputState(move_x=1, move_y=1), DT, NO_BLOCK, ALWAYS_JUMP)  # 右 与当前朝向同轴 -> 保持
        assert p.facing == "right"
        p.update(InputState(move_y=-1), DT, NO_BLOCK, ALWAYS_JUMP)
        assert p.facing == "up"
        p.update(InputState(move_x=-1, move_y=1), DT, NO_BLOCK, ALWAYS_JUMP)  # 与 up 无关 -> 取横向
        assert p.facing == "left"

    def test_attack_emits_exactly_one_hitbox_when_active_starts(self):
        p = Player(CFG, 0, 0)
        p.update(InputState(attack=True), DT, NO_BLOCK, ALWAYS_JUMP)
        assert p.attacking and p.slash_phase == "windup"
        hits = [b for b in run(p, InputState(), 30) if b is not None]
        assert hits == [slash_box((0, 0, 20, 20), "down", 30, 40)]
        assert not p.attacking  # 结束后回到空闲

    def test_player_freezes_while_attacking(self):
        p = Player(CFG, 0, 0)
        p.update(InputState(attack=True), DT, NO_BLOCK, ALWAYS_JUMP)
        run(p, InputState(move_x=1), 10)
        assert p.x == 0 and p.y == 0 and not p.moving

    def test_large_dt_skipping_to_active_still_hits(self):
        """dt 大于前摇时同一帧直接跨入 active，判定框不能被吞掉。"""
        p = Player(CFG, 0, 0)
        p.update(InputState(attack=True), DT, NO_BLOCK, ALWAYS_JUMP)
        assert p.update(InputState(), 0.5, NO_BLOCK, ALWAYS_JUMP) is not None
        assert not p.attacking  # 0.5s > 总时长 0.3s，同帧结束


class TestPlayerJump:
    def test_jump_goes_forward_in_facing_direction_and_lands_exactly(self):
        p = Player(CFG, 0, 0)  # 初始朝下
        start_jump(p)
        assert p.jump_from == (0, 0) and p.jump_to == (0, 60)
        assert p.x == 0 and p.y == 0 and not p.moving  # 按键那一帧只起跳不位移
        run(p, InputState(), 15)
        assert not p.jumping and (p.x, p.y) == (0, 60) and p.facing == "down"

    def test_jump_without_direction_uses_current_facing(self):
        p = Player(CFG, 0, 0)
        p.update(InputState(move_x=-1), DT, NO_BLOCK, ALWAYS_JUMP)  # 朝左走了一帧 -> x=-2
        start_jump(p)
        assert p.jump_to == (-62, 0)

    def test_direction_held_in_same_frame_steers_the_jump(self):
        p = Player(CFG, 0, 0)  # 朝下，同帧按右 + K -> 朝右跳
        start_jump(p, InputState(move_x=1, jump=True))
        assert p.facing == "right" and p.jump_to == (60, 0)

    def test_diagonal_input_jumps_along_facing_axis(self):
        p = Player(CFG, 0, 0)
        p.update(InputState(move_x=1), DT, NO_BLOCK, ALWAYS_JUMP)  # x=2
        start_jump(p, InputState(move_x=1, move_y=1, jump=True))
        assert p.jump_to == (62, 0)

    def test_can_jump_receives_path_bounding_box_and_landing(self):
        seen = []

        def can_jump(path, landing):
            seen.append((path, landing))
            return True

        p = Player(CFG, 10, 20)  # 朝下
        start_jump(p, can_jump=can_jump)
        assert seen == [((10, 20, 20, 80), (10, 80, 20, 20))]

    def test_refused_jump_keeps_walking_normally(self):
        p = Player(CFG, 0, 0)
        p.update(InputState(move_x=1, jump=True), DT, NO_BLOCK, NEVER_JUMP)
        assert not p.jumping and p.x == pytest.approx(2.0) and p.moving

    def test_air_height_follows_parabola(self):
        p = Player(CFG, 0, 0)
        start_jump(p)
        assert p.air_height == 0.0
        run(p, InputState(), 6)  # 累计 6/12 帧 -> 中点最高
        assert p.air_height == pytest.approx(10.0)
        run(p, InputState(), 9)
        assert p.air_height == 0.0

    def test_facing_and_direction_are_locked_mid_air(self):
        p = Player(CFG, 0, 0)
        p.update(InputState(move_x=1), DT, NO_BLOCK, ALWAYS_JUMP)  # x=2
        start_jump(p)
        run(p, InputState(move_x=-1, move_y=1), 10)  # 仍在空中（10/12 帧），反方向输入无效
        assert p.jumping and p.facing == "right" and p.y == 0
        assert p.x == pytest.approx(2.0 + 60 * 10 / 12)
        run(p, InputState(), 5)
        assert not p.jumping and (p.x, p.y) == (62, 0)

    def test_midair_attack_press_frame_emits_cell_range_box(self):
        """空中按刀：当帧立即出刀，判定区 = 当前覆盖格 + 跳跃方向一格，跳跃照常飞完。"""
        p = Player(CFG, 0, 0)  # 朝下跳，落点 (0, 60)
        start_jump(p)
        run(p, InputState(), 5)  # 5/12 帧，y=25，身体骑在 0、1 两行
        box = p.update(InputState(attack=True), DT, NO_BLOCK, ALWAYS_JUMP)
        assert p.attacking and p.jumping and p.attack_midair
        # x 0..20 -> 第 0 列；y 25..45 -> 第 0、1 行，再向下多一格 -> 行 0..2（高 96）
        assert box == (0.0, 0.0, 32.0, 96.0)
        run(p, InputState(), 20)
        assert not p.jumping and not p.attacking and (p.x, p.y) == (0, 60)  # 落点不受出刀影响

    def test_midair_attack_judges_once_then_cooldown_same_as_ground(self):
        """空中斩只在按下帧判定一次；冷却期内（滞空+落地）连按无效，期满恢复普通地面刀。"""
        p = Player(CFG, 0, 0)
        start_jump(p)
        run(p, InputState(), 5)
        assert p.update(InputState(attack=True), DT, NO_BLOCK, ALWAYS_JUMP) is not None
        p.update(InputState(attack=True), DT, NO_BLOCK, ALWAYS_JUMP)  # 冷却内再按
        t_before = p.attack_t
        rest = [b for b in run(p, InputState(attack=True), 10) if b is not None]  # 含落地
        assert rest == [] and p.attack_t > t_before  # 连按没重置冷却、没补发判定框
        run(p, InputState(), 10)  # 松开按键，冷却走完（0.3s）
        assert not p.attacking and not p.attack_midair
        p.update(InputState(attack=True), DT, NO_BLOCK, ALWAYS_JUMP)
        assert p.attacking and not p.attack_midair and p.slash_phase == "windup"
        boxes = [b for b in run(p, InputState(), 30) if b is not None]
        assert boxes == [slash_box((0, 60, 20, 20), "down", 30, 40)]  # 地面刀照旧

    def test_attack_pressed_on_landing_frame_judges_at_press_spot(self):
        """与落地同帧按刀：当帧已出刀，判定仍取按下瞬间（空中位置）的格子。"""
        p = Player(CFG, 0, 0)
        start_jump(p)
        # jump_t 按 DT 逐次累加有浮点尾差，第 13 次推进才越过 0.2s：先推 12 帧仍滞空，
        # 第 13 帧（按刀帧）恰好落地
        run(p, InputState(), 12)
        box = p.update(InputState(attack=True), DT, NO_BLOCK, ALWAYS_JUMP)
        assert not p.jumping and p.attacking and p.attack_midair  # 落地且当帧出刀
        assert (p.x, p.y) == (0, 60)
        # 按下瞬间 y≈60：身体骑在 1、2 两行，向下多一格 -> 行 1..3
        assert box == (0.0, 32.0, 32.0, 96.0)

    def test_cannot_jump_while_attacking(self):
        p = Player(CFG, 0, 0)
        p.update(InputState(attack=True), DT, NO_BLOCK, ALWAYS_JUMP)
        run(p, InputState(jump=True), 5)
        assert not p.jumping and p.attacking

    def test_attack_wins_when_both_pressed_together(self):
        p = Player(CFG, 0, 0)
        p.update(InputState(attack=True, jump=True), DT, NO_BLOCK, ALWAYS_JUMP)
        assert p.attacking and not p.jumping

    def test_large_dt_lands_exactly_on_landing_spot(self):
        p = Player(CFG, 100.5, 200.25)
        start_jump(p)
        p.update(InputState(), 0.5, NO_BLOCK, ALWAYS_JUMP)
        assert not p.jumping and (p.x, p.y) == (100.5, 260.25)


class TestDummy:
    def test_take_hit_reduces_hp_flashes_and_knocks_back(self):
        d = Dummy(DUMMY_CFG, 100, 100)
        d.take_hit(10, 1, 0)
        assert d.hp == 15 and d.alive and d.flash_t > 0
        for _ in range(10):
            d.update(DT, NO_BLOCK)
        assert d.x == pytest.approx(130.0, abs=1.0) and d.y == 100  # 100 + 300px/s * 0.1s
        assert d.flash_t <= 0

    def test_lethal_hit_kills_then_fades_out(self):
        d = Dummy(DUMMY_CFG, 100, 100)
        for _ in range(3):
            d.take_hit(10, 0, 1)
        assert d.hp == 0 and not d.alive and not d.removed and d.opacity == 1.0
        for _ in range(15):  # 0.25s：淡出到一半
            d.update(DT, NO_BLOCK)
        assert 0.0 < d.opacity < 1.0
        for _ in range(20):  # 累计 > 0.5s
            d.update(DT, NO_BLOCK)
        assert d.removed and d.opacity == 0.0

    def test_dead_target_ignores_further_hits(self):
        d = Dummy(DUMMY_CFG, 100, 100)
        for _ in range(3):
            d.take_hit(10, 1, 0)
        for _ in range(10):
            d.update(DT, NO_BLOCK)
        flash_before = d.flash_t
        d.take_hit(10, 1, 0)
        assert d.hp == 0 and d.flash_t == flash_before

    def test_knockback_stops_at_wall(self):
        m = TileMap(["." * 4 + "T"] * 5, 32, "T")  # 右列是墙 x=128
        d = Dummy(DUMMY_CFG, 100, 0)  # 右边 126，离墙 2px
        d.take_hit(10, 1, 0)
        for _ in range(10):
            d.update(DT, m.rect_hits_solid)
        assert d.x == 102

    def test_knockback_stops_at_river_bank(self):
        """河流/坑同样阻挡击退：木桩怪不能被打进河里。"""
        m = TileMap(["." * 4 + "~"] * 5, 32, "", "~")  # 右列是河 x=128
        d = Dummy(DUMMY_CFG, 100, 0)
        d.take_hit(10, 1, 0)
        for _ in range(10):
            d.update(DT, lambda r: m.rect_hits_solid(r) or m.rect_hits_gap(r))
        assert d.x == 102
