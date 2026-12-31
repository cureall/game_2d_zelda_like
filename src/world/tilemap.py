"""瓦片地图：ASCII 字符网格 -> 地形查询（纯逻辑层，禁止 import pygame）。

地形四大类：平地（未声明的字符，可走可跳）、障碍物 solid（树/石头：不可走、不可跳过）、
河流/坑 gap（不可走、1 格宽可跳过）。越界视为障碍物，天然形成地图边界。
"""

import math
from collections.abc import Iterator

from src.systems.collision import Rect

# 吸收浮点坐标落在瓦片边界上时的误差，避免“刚好贴边”被误判为碰撞
_EPS = 1e-6


class TileMap:
    def __init__(self, rows: list[str], tile_size: int, solid_tiles: str | list[str], gap_tiles: str | list[str] = ""):
        self.rows = rows
        self.tile_size = tile_size
        self.solid_tiles = set(solid_tiles)
        self.gap_tiles = set(gap_tiles)
        self.cols = max(len(r) for r in rows)
        self.count = len(rows)
        self.width = self.cols * tile_size
        self.height = self.count * tile_size

    def tile_at(self, tx: int, ty: int) -> str:
        """返回瓦片字符；越界返回空串。"""
        if 0 <= ty < self.count and 0 <= tx < len(self.rows[ty]):
            return self.rows[ty][tx]
        return ""

    def is_solid(self, tx: int, ty: int) -> bool:
        """障碍物（树/石头）或越界。"""
        t = self.tile_at(tx, ty)
        return not t or t in self.solid_tiles

    def is_gap(self, tx: int, ty: int) -> bool:
        """河流/坑道：行走被阻挡，但跳跃可以越过。"""
        return self.tile_at(tx, ty) in self.gap_tiles

    def is_walkable(self, tx: int, ty: int) -> bool:
        """平地：在界内，且既非障碍物也非河流/坑道。"""
        return not self.is_solid(tx, ty) and not self.is_gap(tx, ty)

    def _tiles_under(self, rect: Rect) -> Iterator[tuple[int, int]]:
        """枚举矩形覆盖到的瓦片下标 (tx, ty)；刚好贴边不算覆盖。"""
        x, y, w, h = rect
        ts = self.tile_size
        tx0 = int((x + _EPS) // ts)
        tx1 = (math.ceil(x + w - _EPS) - 1) // ts
        ty0 = int((y + _EPS) // ts)
        ty1 = (math.ceil(y + h - _EPS) - 1) // ts
        for ty in range(ty0, ty1 + 1):
            for tx in range(tx0, tx1 + 1):
                yield tx, ty

    def rect_hits_solid(self, rect: Rect) -> bool:
        """矩形覆盖到的任意瓦片为障碍物（或越界）即返回 True。"""
        return any(self.is_solid(tx, ty) for tx, ty in self._tiles_under(rect))

    def rect_hits_gap(self, rect: Rect) -> bool:
        """矩形覆盖到的任意瓦片为河流/坑道即返回 True。"""
        return any(self.is_gap(tx, ty) for tx, ty in self._tiles_under(rect))

    def rect_on_walkable(self, rect: Rect) -> bool:
        """矩形覆盖到的每一格都是平地——跳跃落点校验用。"""
        return all(self.is_walkable(tx, ty) for tx, ty in self._tiles_under(rect))

    def to_pixels(self, tile_pos: tuple[int, int]) -> tuple[float, float]:
        """瓦片坐标 -> 瓦片左上角像素坐标。"""
        tx, ty = tile_pos
        return tx * self.tile_size, ty * self.tile_size
