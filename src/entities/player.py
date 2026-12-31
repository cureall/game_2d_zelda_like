"""玩家：四向移动 + 挥砍 + 跳跃状态机（纯逻辑层，禁止 import pygame）。"""

import math
from collections.abc import Callable
from dataclasses import dataclass

from src.systems import combat
from src.systems.collision import Rect, move_and_slide, translate, union


@dataclass
class InputState:
    """一帧的输入快照，由 core 层从键盘状态转换而来。"""
    move_x: float = 0.0  # -1 / 0 / 1
    move_y: float = 0.0
    attack: bool = False  # 本帧按下挥砍（边沿触发，按住不算）
    jump: bool = False  # 本帧按下跳跃（边沿触发，按住不算）
    restart: bool = False  # 本帧按下重开


class Player:
    alive = True  # Phase 1 玩家无血量、不会死亡

    def __init__(self, cfg: dict, x: float, y: float):
        self.x, self.y = float(x), float(y)
        self.w, self.h = cfg["width"], cfg["height"]
        self.speed = cfg["speed"]
        self.damage = cfg["attack_damage"]
        self.reach = cfg["attack_reach"]
        self.slash_width = cfg["attack_width"]
        self.windup, self.active, self.recovery = cfg["windup"], cfg["active"], cfg["recovery"]
        self.jump_distance = cfg["jump_distance"]
        self.jump_duration = cfg["jump_duration"]
        self.jump_height = cfg["jump_height"]
        self.tile_size = cfg["tile_size"]  # 空中斩按「当前格 + 跳跃方向格」判定用
        self.facing = "down"
        self.attack_t = -1.0  # < 0 表示不在攻击中，否则为攻击已进行秒数
        self.attack_midair = False  # 本刀是否起手于空中（空中斩：按下即判定，刀光滞空常亮）
        self.jump_t = -1.0  # < 0 表示不在跳跃中，否则为跳跃已进行秒数
        self.jump_from = (self.x, self.y)  # 起跳点
        self.jump_to = (self.x, self.y)  # 落点（起跳时已校验过的平地）
        self.moving = False

    @property
    def rect(self) -> Rect:
        return (self.x, self.y, self.w, self.h)

    @property
    def attacking(self) -> bool:
        return self.attack_t >= 0.0

    @property
    def jumping(self) -> bool:
        return self.jump_t >= 0.0

    @property
    def air_height(self) -> float:
        """离地高度（px）：抛物线，起跳/落地为 0、中点最高。渲染把身体上移这么多。"""
        if not self.jumping:
            return 0.0
        u = min(1.0, self.jump_t / self.jump_duration)
        return self.jump_height * 4 * u * (1 - u)

    @property
    def slash_phase(self) -> str | None:
        """当前攻击阶段：windup / active / recovery，未攻击时为 None。"""
        if self.attack_t < 0.0:
            return None
        if self.attack_t < self.windup:
            return "windup"
        if self.attack_t < self.windup + self.active:
            return "active"
        return "recovery"

    def update(self, inp: InputState, dt: float, blocked: Callable[[Rect], bool],
               can_jump: Callable[[Rect, Rect], bool]) -> Rect | None:
        """推进一帧。返回本帧产生的判定框：地面刀在刚进入 active 阶段那一帧返回身前框；
        空中刀在按下当帧返回「当前格 + 跳跃方向格」；其余帧返回 None。

        can_jump(path, landing)：跳跃校验，path 为飞行路径包围盒（起跳 ∪ 落点），landing 为落点矩形。
        """
        self.moving = False
        if self.jumping:
            box = None
            if inp.attack and not self.attacking:
                box = self._start_midair_attack()
            self._advance_jump(dt)
            if self.attacking:
                self._advance_attack(dt)  # 与跳跃并行计时，保证出刀间隔与地面一致
            return box
        if self.attacking:
            return self._advance_attack(dt)
        if inp.attack:
            self.attack_t = 0.0
            self.attack_midair = False
            return None
        self._face(inp)  # 先定朝向：同一帧按住方向 + K 时朝新方向跳
        if inp.jump and self._start_jump(can_jump):
            return None
        self._walk(inp, dt, blocked)
        return None

    def _start_midair_attack(self) -> Rect:
        """空中斩：跳跃中按下出刀——当帧立即按「当前格 + 跳跃方向格」判定，
        跳跃本身照常推进完毕；攻击计时随后并行走完，出刀间隔与地面完全一致。"""
        self.attack_t = 0.0
        self.attack_midair = True
        return combat.jump_slash_box(self.rect, self.facing, self.tile_size)

    def _advance_attack(self, dt: float) -> Rect | None:
        before = self.attack_t
        self.attack_t += dt
        box = None
        # 空中斩在按下当帧已判定，active 起点不再补发地面判定框
        if not self.attack_midair and before < self.windup <= self.attack_t:
            box = combat.slash_box(self.rect, self.facing, self.reach, self.slash_width)
        if self.attack_t >= self.windup + self.active + self.recovery:
            self.attack_t = -1.0
            self.attack_midair = False
        return box

    def _start_jump(self, can_jump: Callable[[Rect, Rect], bool]) -> bool:
        """朝当前朝向起跳：路径不穿障碍物、落点是平地才允许，否则不起跳。返回是否起跳。"""
        dx, dy = combat.FACING_VECTORS[self.facing]
        landing = translate(self.rect, dx * self.jump_distance, dy * self.jump_distance)
        if not can_jump(union(self.rect, landing), landing):
            return False
        self.jump_from = (self.x, self.y)
        self.jump_to = (landing[0], landing[1])
        self.jump_t = 0.0
        return True

    def _advance_jump(self, dt: float) -> None:
        """跳跃中：位置从起点线性插值到落点，期间不走碰撞（河流/坑道从脚下越过）。"""
        self.jump_t += dt
        if self.jump_t >= self.jump_duration:
            self.x, self.y = self.jump_to  # 落地取校验过的精确落点，避免插值误差
            self.jump_t = -1.0
            return
        u = self.jump_t / self.jump_duration
        fx, fy = self.jump_from
        self.x = fx + (self.jump_to[0] - fx) * u
        self.y = fy + (self.jump_to[1] - fy) * u

    def _face(self, inp: InputState) -> None:
        h = "right" if inp.move_x > 0 else "left" if inp.move_x < 0 else None
        v = "down" if inp.move_y > 0 else "up" if inp.move_y < 0 else None
        if h and v:
            # 斜向移动：保持当前朝向所在轴，避免抖动
            if self.facing not in (h, v):
                self.facing = h
        elif h:
            self.facing = h
        elif v:
            self.facing = v

    def _walk(self, inp: InputState, dt: float, blocked: Callable[[Rect], bool]) -> None:
        if not (inp.move_x or inp.move_y):
            return
        length = math.hypot(inp.move_x, inp.move_y)
        dx = inp.move_x / length * self.speed * dt
        dy = inp.move_y / length * self.speed * dt
        self.x, self.y = move_and_slide((self.x, self.y), (self.w, self.h), (dx, dy), blocked)
        self.moving = True
