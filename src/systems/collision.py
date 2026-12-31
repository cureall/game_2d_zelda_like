"""碰撞逻辑：AABB 判定与贴墙滑动（纯逻辑层，禁止 import pygame）。

矩形统一用 (x, y, w, h) 表示，x/y 为左上角。
"""

from collections.abc import Callable

Rect = tuple[float, float, float, float]


def overlap(a: Rect, b: Rect) -> bool:
    """两个 AABB 是否相交；仅边缘接触不算相交。"""
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah


def translate(rect: Rect, dx: float, dy: float) -> Rect:
    """矩形平移 (dx, dy)。"""
    x, y, w, h = rect
    return (x + dx, y + dy, w, h)


def union(a: Rect, b: Rect) -> Rect:
    """两个矩形的并集包围盒（如跳跃路径 = 起跳矩形 ∪ 落点矩形）。"""
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    x, y = min(ax, bx), min(ay, by)
    return (x, y, max(ax + aw, bx + bw) - x, max(ay + ah, by + bh) - y)


def move_and_slide(
    pos: tuple[float, float],
    size: tuple[float, float],
    delta: tuple[float, float],
    blocked: Callable[[Rect], bool],
) -> tuple[float, float]:
    """按 delta 分轴移动一个 AABB，撞到障碍时贴着障碍滑行。

    blocked(rect) 返回该矩形是否撞到障碍物。逐像素推进，被挡住后在最后一个像素内
    二分逼近，保证与障碍贴合（不留缝隙）。
    """
    x, y = pos
    w, h = size
    dx, dy = delta
    x = _slide(x, dx, lambda v: blocked((v, y, w, h)))
    y = _slide(y, dy, lambda v: blocked((x, v, w, h)))
    return x, y


def _slide(start: float, delta: float, hits: Callable[[float], bool]) -> float:
    pos = start
    step = 1.0 if delta > 0 else -1.0
    remaining = abs(delta)
    while remaining > 0:
        n = min(1.0, remaining)
        if hits(pos + step * n):
            pos = _approach(pos, pos + step * n, hits)
            break
        pos += step * n
        remaining -= n
    return pos


def _approach(free: float, blocked_at: float, hits: Callable[[float], bool]) -> float:
    """free 可通行、blocked_at 被阻挡：二分逼近最远的可通行位置（精度 1/256 px）。"""
    for _ in range(8):
        mid = (free + blocked_at) / 2
        if hits(mid):
            blocked_at = mid
        else:
            free = mid
    return free
