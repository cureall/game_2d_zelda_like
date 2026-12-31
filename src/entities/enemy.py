"""木桩怪：不会移动的靶子，具备血量、受击反馈、击退与死亡（纯逻辑层，禁止 import pygame）。"""

from collections.abc import Callable

from src.systems.collision import Rect, move_and_slide


class Dummy:
    def __init__(self, cfg: dict, x: float, y: float):
        self.x, self.y = float(x), float(y)
        self.w, self.h = cfg["width"], cfg["height"]
        self.max_hp = self.hp = cfg["hp"]
        self.flash_duration = cfg["hit_flash"]
        self.kb_speed = cfg["knockback_speed"]
        self.kb_duration = cfg["knockback_time"]
        self.death_linger = cfg["death_linger"]
        self.flash_t = 0.0  # 剩余闪白时间
        self.kb_t = 0.0  # 剩余击退时间
        self.kb_vx = self.kb_vy = 0.0
        self.death_t = 0.0  # 死亡后已过去的时间

    @property
    def rect(self) -> Rect:
        return (self.x, self.y, self.w, self.h)

    @property
    def alive(self) -> bool:
        return self.hp > 0

    @property
    def removed(self) -> bool:
        """死亡淡出结束，可从场景移除。"""
        return not self.alive and self.death_t >= self.death_linger

    @property
    def opacity(self) -> float:
        """渲染用：存活为 1，死亡后线性淡出到 0。"""
        if self.alive:
            return 1.0
        return max(0.0, 1.0 - self.death_t / self.death_linger)

    def take_hit(self, damage: int, dir_x: float, dir_y: float) -> None:
        """受击：扣血、闪白、沿 (dir_x, dir_y) 方向击退。死亡后不再响应。"""
        if not self.alive:
            return
        self.hp = max(0, self.hp - damage)
        self.flash_t = self.flash_duration
        self.kb_vx, self.kb_vy = dir_x * self.kb_speed, dir_y * self.kb_speed
        self.kb_t = self.kb_duration

    def update(self, dt: float, blocked: Callable[[Rect], bool]) -> None:
        if self.flash_t > 0.0:
            self.flash_t -= dt
        if self.kb_t > 0.0:
            step = min(dt, self.kb_t)  # 到期那一帧只走剩余时间，击退距离 = 速度 × 时间
            self.kb_t -= dt
            self.x, self.y = move_and_slide(
                (self.x, self.y), (self.w, self.h), (self.kb_vx * step, self.kb_vy * step), blocked
            )
        if not self.alive:
            self.death_t += dt
