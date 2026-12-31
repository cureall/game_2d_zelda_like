"""渲染冒烟测试：用 dummy 显示驱动（不弹窗）跑通真实配置下的渲染与完整击杀流程。

依赖 pygame；没有安装时整文件跳过。
"""

import os
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame
import pytest

pytest.importorskip("pygame")
yaml = pytest.importorskip("yaml")

from src.core.game import Game
from src.entities.player import InputState
from src.render.renderer import PIT, SLASH, TUNIC, WATER, Renderer
from src.world.tilemap import TileMap

ROOT = Path(__file__).resolve().parents[1]
DT = 1 / 60


def load(name):
    return yaml.safe_load((ROOT / "config" / name).read_text(encoding="utf-8"))


JUMP_FRAMES = int(load("settings.yaml")["player"]["jump_duration"] / DT) + 5  # 跑完一次跳跃所需帧数


@pytest.fixture(scope="module")
def pygame_env():
    pygame.init()
    yield
    pygame.quit()


def build():
    settings, map_cfg = load("settings.yaml"), load("map_demo.yaml")
    tilemap = TileMap(map_cfg["tiles"], settings["tile_size"], map_cfg["solid"], map_cfg["gap"])
    game = Game(settings, tilemap, map_cfg, Renderer(settings, tilemap))
    screen = pygame.Surface((settings["window"]["width"], settings["window"]["height"]))
    return game, game.renderer, screen


def frames(game, renderer, screen, inp, n):
    for _ in range(n):
        game.step(inp, DT)
        renderer.draw(screen, game)


def count_pixels(surface, color, tol=12):
    return pygame.mask.from_threshold(surface, color, (tol, tol, tol, 0)).count()


def test_full_kill_flow_renders_on_real_map(pygame_env):
    game, renderer, screen = build()
    enemy = game.enemies[0]
    assert renderer.ground.get_size() == screen.get_size()  # 地图铺满窗口
    frames(game, renderer, screen, InputState(move_x=1, move_y=-1), 20)  # 开局走动

    game.player.x, game.player.y = enemy.x - 60, enemy.y  # 传送到木桩怪左侧
    frames(game, renderer, screen, InputState(move_x=1), 30)  # 贴身
    assert enemy.hp == enemy.max_hp

    for expected_hp in (66, 32, 0):
        frames(game, renderer, screen, InputState(move_x=1), 10)
        game.step(InputState(attack=True), DT)
        saw_slash = False
        for _ in range(30):
            game.step(InputState(), DT)
            renderer.draw(screen, game)
            saw_slash |= count_pixels(screen, SLASH) > 0  # 刀光确实画出来了
        assert saw_slash
        assert enemy.hp == expected_hp

    frames(game, renderer, screen, InputState(), 40)
    assert game.won
    renderer.draw(screen, game)  # 胜利 HUD 不崩


def test_new_terrain_is_painted(pygame_env):
    _, renderer, _ = build()
    assert count_pixels(renderer.ground, WATER) > 200  # 河流确实画出来了
    assert count_pixels(renderer.ground, PIT) > 200  # 坑确实画出来了


def test_jump_renders_airborne_with_shadow_and_lands(pygame_env):
    game, renderer, screen = build()
    game.player.x, game.player.y, game.player.facing = 682, 36, "right"  # 真实地图 1 格宽河段，贴左岸
    samples = []  # 每帧：(离地高度, 逻辑身体位置是否还是衣服色, 逻辑投影位置是否比地面暗)
    game.step(InputState(jump=True), DT)
    for _ in range(JUMP_FRAMES):
        game.step(InputState(), DT)
        renderer.draw(screen, game)
        p = game.player
        body_px = (round(p.x) + 11, round(p.y) + 15)
        shadow_px = (round(p.x) + 11, round(p.y) + 23)
        darker = sum(screen.get_at(shadow_px)[:3]) < sum(renderer.ground.get_at(shadow_px)[:3])
        samples.append((p.air_height, screen.get_at(body_px)[:3] == TUNIC, darker))
    peak = max(samples)  # 离地最高那一帧
    assert peak[0] > 10 and not peak[1] and peak[2]  # 身体被抬高、地面留下投影
    assert samples[-1][0] == 0 and samples[-1][1]  # 落地后身体回到逻辑位置
    assert not game.player.jumping and game.player.x == pytest.approx(762, abs=0.01)
    assert game.tilemap.rect_on_walkable(game.player.rect)


def test_midair_slash_renders_immediately_lifted_and_persists(pygame_env):
    """空中斩：按下当帧刀光即出现（贴着空中身体前方，而非等落地），滞空期间常亮。"""
    game, renderer, screen = build()
    game.player.x, game.player.y, game.player.facing = 100, 486, "down"  # 小坑上方贴沿，朝下跳
    game.step(InputState(jump=True), DT)
    frames(game, renderer, screen, InputState(), 13)  # 跳到中段最高点附近
    assert game.player.jumping and game.player.air_height > 20

    game.step(InputState(attack=True), DT)
    p = game.player
    renderer.draw(screen, game)
    # 刀光贴着抬高的身体画在身前：身体正前方一点的像素 = 刀光(α≈230)混地面底色，而非纯地面色
    sx = round(p.x) + p.w // 2
    sy = round(p.y) - round(p.air_height) + p.h + 3
    ground = renderer.ground.get_at((sx, sy))[:3]
    a = 230 / 255
    expected = tuple(round(c * a + g * (1 - a)) for c, g in zip(SLASH, ground))
    got = screen.get_at((sx, sy))[:3]
    assert all(abs(g - e) <= 3 for g, e in zip(got, expected))
    assert count_pixels(screen, SLASH, tol=20) > 0  # 按下当帧刀光已出现，不等落地

    lit = 0
    for _ in range(7):  # 滞空期间刀光常亮（不需要落地才消失）
        game.step(InputState(), DT)
        renderer.draw(screen, game)
        lit += count_pixels(screen, SLASH, tol=20) > 0
    assert lit == 7 and game.player.jumping


def test_refused_jump_still_renders(pygame_env):
    game, renderer, screen = build()
    game.player.x, game.player.y, game.player.facing = 682, 259, "right"  # 2 格宽河段
    frames(game, renderer, screen, InputState(jump=True), 3)
    assert not game.player.jumping and game.player.x == 682
