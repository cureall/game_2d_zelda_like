"""core/game：集成测试——走到木桩怪面前砍死它、R 重开、地形与跳跃。使用真实 settings.yaml。"""

from pathlib import Path

import pytest
import yaml

from src.core.game import Game
from src.entities.player import InputState
from src.world.tilemap import TileMap

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = yaml.safe_load((ROOT / "config" / "settings.yaml").read_text(encoding="utf-8"))
MAP_CFG = yaml.safe_load((ROOT / "config" / "map_demo.yaml").read_text(encoding="utf-8"))

# 5x5 测试地图：一圈树围墙。玩家 (1,2) -> 32,64；木桩怪 (3,2) -> 96,64
ROWS = ["TTTTT", "T...T", "T...T", "T...T", "TTTTT"]
SMALL_MAP = {"player_spawn": [1, 2], "enemies": [{"type": "dummy", "at": [3, 2]}]}
DT = 1 / 60
JUMP_FRAMES = int(SETTINGS["player"]["jump_duration"] / DT) + 5  # 跑完一次跳跃所需帧数（随 settings 的时长自动换算）

# 12x7 测试地图：12 列，第 5 列是竖直河流（x=160..192），玩家 (3,3) -> 96,96，右岸 x >= 192
RIVER_ROWS = ["TTTTTTTTTTTT"] + ["T....~.....T"] * 5 + ["TTTTTTTTTTTT"]
WIDE_RIVER_ROWS = ["TTTTTTTTTTTT"] + ["T....~~....T"] * 5 + ["TTTTTTTTTTTT"]  # 2 格宽
TREE_ROWS = ["TTTTTTTTTTTT"] + ["T....T.....T"] * 5 + ["TTTTTTTTTTTT"]  # 第 5 列是树
OPEN_ROWS = ["TTTTTTTTTTTT"] + ["T..........T"] * 5 + ["TTTTTTTTTTTT"]  # 无河无树的空地
RIVER_MAP = {"player_spawn": [3, 3], "enemies": [{"type": "dummy", "at": [3, 1]}]}  # 木桩怪 96,32

# 12x7：第 3 行是一段横向坑（第 3~8 列，y=96..128），上下各有两行平地，可上下跳
PIT_ROWS = ["TTTTTTTTTTTT", "T..........T", "T..........T", "T..oooooo..T", "T..........T", "T..........T", "TTTTTTTTTTTT"]
WIDE_PIT_ROWS = ["TTTTTTTTTTTT", "T..........T", "T..oooooo..T", "T..oooooo..T", "T..........T", "T..........T", "TTTTTTTTTTTT"]  # 2 格高


def make_game(map_cfg=SMALL_MAP, rows=ROWS, gap="") -> Game:
    tilemap = TileMap(rows, SETTINGS["tile_size"], "T", gap)
    return Game(SETTINGS, tilemap, map_cfg)


def frames(game, inp, n):
    for _ in range(n):
        game.step(inp, DT)


def slash_once(game):
    game.step(InputState(attack=True), DT)  # 按下
    frames(game, InputState(), 30)  # 跑完整次挥砍（0.32s < 30 帧）


def kill_the_dummy(game):
    frames(game, InputState(move_x=1), 60)  # 走到贴着木桩怪
    for _ in range(3):
        frames(game, InputState(move_x=1), 10)  # 木桩怪被击退，追上去
        slash_once(game)


class TestKillLoop:
    def test_player_walks_up_to_dummy_and_is_blocked_by_it(self):
        game = make_game()
        frames(game, InputState(move_x=1), 60)
        assert game.player.x == pytest.approx(74, abs=0.01)  # 96 - 22 贴身不留缝
        assert game.player.facing == "right"
        assert game.enemies[0].hp == 100  # 光走路不造成伤害

    def test_three_slashes_kill_the_dummy_then_win(self):
        game = make_game()
        enemy = game.enemies[0]
        frames(game, InputState(move_x=1), 60)
        for expected_hp in (66, 32):
            frames(game, InputState(move_x=1), 10)
            slash_once(game)
            assert enemy.hp == expected_hp
        # 第三刀致死：致死瞬间只进入淡出，淡出结束才结算胜利
        frames(game, InputState(move_x=1), 10)
        game.step(InputState(attack=True), DT)
        for _ in range(30):
            game.step(InputState(), DT)
            if enemy.hp == 0:
                break
        assert enemy.hp == 0 and not enemy.alive and not enemy.removed and not game.won
        frames(game, InputState(), 40)
        assert game.enemies == [] and game.won

    def test_slash_facing_away_does_nothing(self):
        game = make_game()
        enemy = game.enemies[0]
        frames(game, InputState(move_x=1), 60)
        frames(game, InputState(move_x=-1), 1)  # 转身朝左
        slash_once(game)
        assert enemy.hp == 100

    def test_restart_respawns_everything(self):
        game = make_game()
        kill_the_dummy(game)
        frames(game, InputState(), 40)
        assert game.won
        game.step(InputState(restart=True), DT)
        assert not game.won
        assert (game.player.x, game.player.y) == (32, 64)
        assert len(game.enemies) == 1 and game.enemies[0].hp == 100


class TestRealMap:
    def test_rows_are_uniform_and_declare_terrain_classes(self):
        assert len(set(map(len, MAP_CFG["tiles"]))) == 1  # 每行等长，没有漏字符
        assert MAP_CFG["solid"] == ["T", "R"] and MAP_CFG["gap"] == ["~", "o"]

    def test_spawn_points_are_walkable_and_inside_map(self):
        tilemap = real_tilemap()
        game = Game(SETTINGS, tilemap, MAP_CFG)
        assert tilemap.rect_on_walkable(game.player.rect)
        assert all(tilemap.rect_on_walkable(e.rect) for e in game.enemies)
        w, h = SETTINGS["window"]["width"], SETTINGS["window"]["height"]
        assert (tilemap.width, tilemap.height) == (w, h)  # 地图正好铺满窗口

    def test_jump_distance_jumps_one_tile_gaps_but_never_two(self):
        """跳距约束（CLAUDE.md「地形与跳跃」）：1 格宽能跳过、2 格宽跳不过，横竖向都要满足。"""
        p, ts = SETTINGS["player"], SETTINGS["tile_size"]
        assert p["jump_distance"] >= max(p["width"], p["height"]) + ts
        assert p["jump_distance"] < min(p["width"], p["height"]) + 2 * ts

    def test_narrow_river_section_is_crossable(self):
        """真实地图：上段 1 格宽河（第 22 列 x=704）贴岸朝右跳 -> 落到右岸。"""
        game = Game(SETTINGS, real_tilemap(), MAP_CFG)
        game.player.x, game.player.y, game.player.facing = 682, 36, "right"  # 704-22 贴岸，第 1 行
        game.step(InputState(jump=True), DT)
        assert game.player.jumping
        frames(game, InputState(), JUMP_FRAMES)
        assert not game.player.jumping and game.player.x == pytest.approx(762, abs=0.01)
        assert game.tilemap.rect_on_walkable(game.player.rect)

    def test_wide_river_section_is_not_crossable(self):
        """真实地图：下段 2 格宽河（第 22~23 列）跳不过。"""
        game = Game(SETTINGS, real_tilemap(), MAP_CFG)
        game.player.x, game.player.y, game.player.facing = 682, 259, "right"  # 第 8 行
        game.step(InputState(jump=True), DT)
        assert not game.player.jumping and game.player.x == 682

    def test_small_pit_is_crossable_both_ways(self):
        """真实地图：小坑（第 3~4 列，第 16 行 y=512..544）上下各留了两行平地，两个方向都能跳过。"""
        game = Game(SETTINGS, real_tilemap(), MAP_CFG)
        game.player.x, game.player.y, game.player.facing = 100, 486, "down"  # 上方贴坑沿
        game.step(InputState(jump=True), DT)
        frames(game, InputState(), JUMP_FRAMES)
        assert game.player.y == pytest.approx(566, abs=0.01)  # 落到第 17~18 行
        assert game.tilemap.rect_on_walkable(game.player.rect)

        game = Game(SETTINGS, real_tilemap(), MAP_CFG)
        game.player.x, game.player.y, game.player.facing = 100, 544, "up"  # 下方贴坑沿
        game.step(InputState(jump=True), DT)
        frames(game, InputState(), JUMP_FRAMES)
        assert game.player.y == pytest.approx(464, abs=0.01)  # 落到第 14~15 行

    def test_big_pit_is_not_crossable(self):
        """真实地图：大坑（第 10~16 列，第 17~18 行）2 格高，跳不过。"""
        game = Game(SETTINGS, real_tilemap(), MAP_CFG)
        game.player.x, game.player.y, game.player.facing = 352, 518, "down"  # 第 11 列，上方贴坑沿
        game.step(InputState(jump=True), DT)
        assert not game.player.jumping and game.player.y == 518


def real_tilemap() -> TileMap:
    return TileMap(MAP_CFG["tiles"], SETTINGS["tile_size"], MAP_CFG["solid"], MAP_CFG["gap"])


class TestMidairAttack:
    """空中斩：跳跃中随时出刀，当帧出刀并按「当前格 + 跳跃方向格」判定（画面刀光恒画身前）。"""

    DMG = SETTINGS["player"]["attack_damage"]

    def make_river_game(self, enemy_at):
        """1 格宽河（第 5 列），玩家贴左岸 x≈138 起跳 -> 落右岸 x=218。

        怪要放在落点右侧一格之外（如第 8 列），既不挡落点、也不挡走到河岸的路。
        """
        cfg = {"player_spawn": [3, 3], "enemies": [{"type": "dummy", "at": enemy_at}]}
        game = make_game(cfg, RIVER_ROWS, "~")
        frames(game, InputState(move_x=1), 60)
        assert game.player.x == pytest.approx(138, abs=0.01)  # 贴河岸
        return game

    def test_midair_slash_hits_enemy_in_jump_direction_cell(self):
        """跳河后段出刀：此时「当前格+跳跃方向格」正好覆盖右岸外侧的木桩怪。"""
        game = self.make_river_game([8, 3])
        enemy = game.enemies[0]
        game.step(InputState(jump=True), DT)
        frames(game, InputState(), 24)  # 滞空后段（约 24/28 帧），身体骑在第 6、7 列
        assert game.player.jumping
        game.step(InputState(attack=True), DT)
        assert game.player.attacking and game.player.jumping  # 当帧出刀、仍在空中
        assert enemy.hp == 100 - self.DMG  # 第 8 列 = 按下瞬间的跳跃方向所在格
        frames(game, InputState(), JUMP_FRAMES)
        assert not game.player.jumping and game.player.x == pytest.approx(218, abs=0.01)
        assert game.tilemap.rect_on_walkable(game.player.rect)

    def test_slash_pressed_on_landing_frame_shows_and_hits_immediately(self):
        """与落地同帧按刀：当帧已出刀，判定取按下瞬间（空中）的格子，落地后不补刀。

        jump_duration=0.45s 按 DT 累加有浮点尾差，第 28 次推进才落地：先推 27 帧仍滞空。
        """
        game = self.make_river_game([8, 3])
        enemy = game.enemies[0]
        game.step(InputState(jump=True), DT)
        frames(game, InputState(), 27)
        assert game.player.jumping
        game.step(InputState(attack=True), DT)  # 本帧恰好落地
        assert not game.player.jumping and game.player.attacking and game.player.attack_midair
        assert enemy.hp == 100 - self.DMG
        frames(game, InputState(), 40)  # 冷却期内不重复判定
        assert enemy.hp == 100 - self.DMG

    def test_midair_slash_misses_enemy_out_of_jump_direction_cells(self):
        """身后另一行的怪不在「当前+跳跃方向」格内：出刀了但不命中。"""
        game = self.make_river_game([1, 2])  # 左岸身后，第 2 行
        enemy = game.enemies[0]
        game.step(InputState(jump=True), DT)
        frames(game, InputState(), 13)
        game.step(InputState(attack=True), DT)
        assert game.player.attacking
        assert enemy.hp == 100


class TestJump:
    def test_one_tile_river_can_be_jumped_over(self):
        game = make_game(RIVER_MAP, RIVER_ROWS, "~")
        frames(game, InputState(move_x=1), 60)  # 走到贴着河岸
        assert game.player.x == pytest.approx(138, abs=0.01)  # 160 - 22
        assert game.tilemap.rect_on_walkable(game.player.rect)
        game.step(InputState(jump=True), DT)
        assert game.player.jumping
        frames(game, InputState(), JUMP_FRAMES)  # 跑完整次跳跃
        assert not game.player.jumping
        assert game.player.x == pytest.approx(218, abs=0.01)  # 138 + 80，落在右岸
        assert game.tilemap.rect_on_walkable(game.player.rect)

    def test_two_tile_river_cannot_be_jumped_over(self):
        game = make_game(RIVER_MAP, WIDE_RIVER_ROWS, "~")
        frames(game, InputState(move_x=1), 60)
        game.step(InputState(jump=True), DT)
        assert not game.player.jumping and game.player.x == pytest.approx(138, abs=0.01)

    def test_cannot_jump_too_early_from_the_bank(self):
        """离岸太远起跳会落进河里 -> 不起跳（没有半跳、不会掉进去）。"""
        game = make_game(RIVER_MAP, RIVER_ROWS, "~")
        game.player.x, game.player.y = 110, 96  # 离河岸 160-110-22=28px > 跳距余量 80-54=26
        game.step(InputState(move_x=1, jump=True), DT)
        assert not game.player.jumping and game.tilemap.rect_on_walkable(game.player.rect)

    def test_cannot_jump_over_a_tree(self):
        game = make_game(RIVER_MAP, TREE_ROWS)
        frames(game, InputState(move_x=1), 60)  # 贴着树
        game.step(InputState(jump=True), DT)
        assert not game.player.jumping and game.player.x == pytest.approx(138, abs=0.01)

    def test_cannot_land_on_an_enemy(self):
        """落点压到木桩怪 -> 不起跳；同一起跳点换个纵向（落点不压怪）-> 能跳。"""
        game = make_game(RIVER_MAP, OPEN_ROWS)
        game.player.x, game.player.y, game.player.facing = 36, 32, "right"  # 落点 116..138 压在怪 (96..122, 32..62) 上
        game.step(InputState(jump=True), DT)
        assert not game.player.jumping and game.player.x == 36

        game = make_game(RIVER_MAP, OPEN_ROWS)
        game.player.x, game.player.y, game.player.facing = 36, 96, "right"  # 落点同列但不压怪
        game.step(InputState(jump=True), DT)
        assert game.player.jumping

    def test_one_tile_pit_can_be_jumped_down_and_up(self):
        game = make_game({"player_spawn": [4, 2], "enemies": []}, PIT_ROWS, "o")
        frames(game, InputState(move_y=1), 30)  # 从上往下走到贴着坑沿
        assert game.player.y == pytest.approx(70, abs=0.01)  # 96 - 26
        game.step(InputState(jump=True), DT)
        frames(game, InputState(), JUMP_FRAMES)
        assert game.player.y == pytest.approx(150, abs=0.01)  # 落到坑下方第 4~5 行
        assert game.tilemap.rect_on_walkable(game.player.rect)

        game = make_game({"player_spawn": [4, 5], "enemies": []}, PIT_ROWS, "o")
        frames(game, InputState(move_y=-1), 30)  # 从下往上
        assert game.player.y == pytest.approx(128, abs=0.01)
        game.step(InputState(jump=True), DT)
        frames(game, InputState(), JUMP_FRAMES)
        assert game.player.y == pytest.approx(48, abs=0.01)  # 落到坑上方第 1~2 行

    def test_two_tile_pit_cannot_be_jumped_over(self):
        game = make_game({"player_spawn": [4, 1], "enemies": []}, WIDE_PIT_ROWS, "o")
        frames(game, InputState(move_y=1), 30)
        assert game.player.y == pytest.approx(38, abs=0.01)  # 64 - 26
        game.step(InputState(jump=True), DT)
        assert not game.player.jumping and game.player.y == pytest.approx(38, abs=0.01)

    def test_walking_never_enters_gap(self):
        game = make_game(RIVER_MAP, RIVER_ROWS, "~")
        frames(game, InputState(move_x=1), 120)
        assert game.player.x == pytest.approx(138, abs=0.01)
        assert not game.tilemap.rect_hits_gap(game.player.rect)
