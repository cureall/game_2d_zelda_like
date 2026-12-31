"""战斗判定与结算（纯逻辑层，禁止 import pygame）。

目标对象只需提供 alive 与 rect 两个属性（鸭子类型），系统层不依赖具体实体类。
"""

import math

from src.systems.collision import Rect, overlap

# 贴边不算覆盖（与 TileMap._tiles_under 同一约定）
_EPS = 1e-6

# 四个朝向的单位向量（屏幕坐标，y 向下）
FACING_VECTORS: dict[str, tuple[float, float]] = {
    "up": (0.0, -1.0),
    "down": (0.0, 1.0),
    "left": (-1.0, 0.0),
    "right": (1.0, 0.0),
}


def slash_box(attacker: Rect, facing: str, reach: float, width: float) -> Rect:
    """生成攻击者面前的挥砍判定框。

    reach：从攻击者身体边缘沿朝向伸出的长度；
    width：垂直于朝向的宽度，以攻击者中心线对称。
    """
    x, y, w, h = attacker
    dx, dy = FACING_VECTORS[facing]
    if dx:
        bx = x + w if dx > 0 else x - reach
        return (bx, y + h / 2 - width / 2, reach, width)
    by = y + h if dy > 0 else y - reach
    return (x + w / 2 - width / 2, by, width, reach)


def jump_slash_box(attacker: Rect, facing: str, tile_size: float) -> Rect:
    """空中斩的判定区：攻击者当前覆盖到的格子 + 沿跳跃方向再推进一格。

    空中位置逐帧变化，按格子对齐比身前固定矩形更稳定（画面刀光仍恒画身前）。
    身体骑在多格之间时，覆盖到的格子全部算「当前格」。
    """
    x, y, w, h = attacker
    ts = tile_size
    x0 = math.floor((x + _EPS) / ts) * ts
    y0 = math.floor((y + _EPS) / ts) * ts
    x1 = math.ceil((x + w - _EPS) / ts) * ts
    y1 = math.ceil((y + h - _EPS) / ts) * ts
    dx, dy = FACING_VECTORS[facing]
    if dx > 0:
        x1 += ts
    elif dx < 0:
        x0 -= ts
    elif dy > 0:
        y1 += ts
    else:
        y0 -= ts
    return (float(x0), float(y0), float(x1 - x0), float(y1 - y0))


def find_hits(box: Rect, targets) -> list:
    """返回被判定框覆盖到、且仍存活的目标。"""
    return [t for t in targets if t.alive and overlap(box, t.rect)]
