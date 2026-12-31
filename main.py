"""2D Zelda-like - Phase 1 最小可玩 demo。运行：python main.py"""

from pathlib import Path

import pygame
import yaml

from src.core.game import Game
from src.render.renderer import Renderer
from src.world.tilemap import TileMap

ROOT = Path(__file__).resolve().parent


def load_yaml(rel_path: str) -> dict:
    with open(ROOT / rel_path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def main() -> None:
    settings = load_yaml("config/settings.yaml")
    map_cfg = load_yaml("config/map_demo.yaml")
    tilemap = TileMap(map_cfg["tiles"], settings["tile_size"], map_cfg["solid"], map_cfg.get("gap", ""))

    pygame.init()
    try:
        screen = pygame.display.set_mode((settings["window"]["width"], settings["window"]["height"]))
        pygame.display.set_caption(settings["window"]["title"])
        Game(settings, tilemap, map_cfg, Renderer(settings, tilemap)).run(screen)
    finally:
        pygame.quit()


if __name__ == "__main__":
    main()
