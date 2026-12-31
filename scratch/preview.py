"""临时预览：无头渲染几帧关键画面到 scratch/，人工核对后删除。"""

import os
import sys
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"

import pygame  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from main import load_yaml  # noqa: E402
from src.core.game import Game  # noqa: E402
from src.entities.player import InputState  # noqa: E402
from src.render.renderer import Renderer  # noqa: E402
from src.world.tilemap import TileMap  # noqa: E402

DT = 1 / 60
OUT = ROOT / "scratch"


def frames(game, renderer, screen, inp, n, stop_when=None):
    for _ in range(n):
        game.step(inp, DT)
        renderer.draw(screen, game)
        if stop_when and stop_when():
            return


def main():
    pygame.init()
    settings = load_yaml("config/settings.yaml")
    map_cfg = load_yaml("config/map_demo.yaml")
    tilemap = TileMap(map_cfg["tiles"], settings["tile_size"], map_cfg["solid"])
    game = Game(settings, tilemap, map_cfg, Renderer(settings, tilemap))
    renderer = game.renderer
    screen = pygame.Surface((settings["window"]["width"], settings["window"]["height"]))

    renderer.draw(screen, game)
    pygame.image.save(screen, OUT / "1_start.png")

    enemy = game.enemies[0]
    game.player.x, game.player.y = enemy.x - 60, enemy.y
    frames(game, renderer, screen, InputState(move_x=1), 30)
    for _ in range(2):  # 先砍两刀让血条变化
        frames(game, renderer, screen, InputState(move_x=1), 10)
        game.step(InputState(attack=True), DT)
        frames(game, renderer, screen, InputState(), 4)
        pygame.image.save(screen, OUT / "2_slash.png")
        frames(game, renderer, screen, InputState(), 26)

    frames(game, renderer, screen, InputState(move_x=1), 10)
    game.step(InputState(attack=True), DT)
    frames(game, renderer, screen, InputState(), 4)
    pygame.image.save(screen, OUT / "3_lethal_slash.png")
    frames(game, renderer, screen, InputState(), 30)
    pygame.image.save(screen, OUT / "4_victory.png")
    print("saved:", sorted(p.name for p in OUT.glob("*.png")))


if __name__ == "__main__":
    main()
