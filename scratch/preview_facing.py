"""临时预览：四个朝向各截一张挥砍 active 帧，拼成一张图核对刀光方向。看完即删。"""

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
from src.systems.combat import slash_box  # noqa: E402
from src.world.tilemap import TileMap  # noqa: E402

DT = 1 / 60


def main():
    pygame.init()
    settings = load_yaml("config/settings.yaml")
    map_cfg = load_yaml("config/map_demo.yaml")
    tilemap = TileMap(map_cfg["tiles"], settings["tile_size"], map_cfg["solid"])
    game = Game(settings, tilemap, map_cfg, Renderer(settings, tilemap))
    renderer = game.renderer
    screen = pygame.Surface((settings["window"]["width"], settings["window"]["height"]))
    p = game.player
    p.x, p.y = 440, 300  # 站在地图中央空地

    tiles = []
    for move in (InputState(move_x=1), InputState(move_y=1), InputState(move_x=-1), InputState(move_y=-1)):
        for _ in range(30):  # 先把上一轮的攻击跑完（攻击期间转向/再攻击会被锁定）
            p.update(InputState(), DT, lambda r: False)
        p.x, p.y = 440, 300
        p.update(move, DT, lambda r: False)  # 转向
        p.update(InputState(attack=True), DT, lambda r: False)
        box = None
        for _ in range(10):  # 推进到收招初期：此时是完整扇形；判定框只在进入 active 那一帧返回
            box = p.update(InputState(), DT, lambda r: False) or box
        renderer.draw(screen, game)
        pygame.draw.rect(screen, (255, 0, 255), box, 1)  # 画出真实判定框对照
        tiles.append(pygame.transform.scale(screen.subsurface(pygame.Rect(380, 240, 140, 140)), (280, 280)))
        print(f"facing={p.facing:5s} slash_box={tuple(round(v, 1) for v in box)}")

    sheet = pygame.Surface((280 * 4, 280))
    for i, t in enumerate(tiles):
        sheet.blit(t, (280 * i, 0))
    pygame.image.save(sheet, ROOT / "scratch" / "5_facing.png")


if __name__ == "__main__":
    main()
