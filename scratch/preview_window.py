"""临时验证：真实显示驱动下启动游戏，1.5 秒后自动退出，报告窗口/字体/帧率。看完即删。"""

import sys
from pathlib import Path

import pygame

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from main import load_yaml  # noqa: E402
from src.core.game import Game  # noqa: E402
from src.render.renderer import Renderer  # noqa: E402
from src.world.tilemap import TileMap  # noqa: E402


class CountingGame(Game):
    frames = 0

    def step(self, inp, dt):
        self.frames += 1
        super().step(inp, dt)


def main():
    settings = load_yaml("config/settings.yaml")
    map_cfg = load_yaml("config/map_demo.yaml")
    tilemap = TileMap(map_cfg["tiles"], settings["tile_size"], map_cfg["solid"])
    pygame.init()
    try:
        # 与 main.py 完全相同的启动路径
        screen = pygame.display.set_mode((settings["window"]["width"], settings["window"]["height"]))
        pygame.display.set_caption(settings["window"]["title"])
        game = CountingGame(settings, tilemap, map_cfg, Renderer(settings, tilemap))
        pygame.time.set_timer(pygame.QUIT, 1500)  # 1.5s 后自动关窗
        game.run(screen)
        print(f"driver={pygame.display.get_driver()} window={screen.get_size()}")
        print(f"help_font={game.renderer.font_help}")
        print(f"frames={game.frames} in 1.5s (~{game.frames / 1.5:.0f} fps)")
    finally:
        pygame.quit()


if __name__ == "__main__":
    main()
