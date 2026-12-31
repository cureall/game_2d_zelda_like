"""核心层：游戏循环与场景协调，把输入、实体、系统、渲染串起来。"""

from collections.abc import Callable

import pygame

from src.entities.enemy import Dummy
from src.entities.player import InputState, Player
from src.systems import combat
from src.systems.collision import Rect, overlap

MAX_FRAME_DT = 0.05  # 切出窗口再切回时，不让单帧 dt 过大
ENEMY_TYPES = {"dummy": Dummy}


def _key_codes(names) -> frozenset[int]:
    """把配置里的键名（pygame 常量 K_ 之后的部分）解析为键码集合。

    pygame 常量规则：单字符键小写（K_a / K_0），功能键大写（K_UP / K_SPACE）。
    """
    if isinstance(names, str):
        names = [names]
    codes = []
    for name in names:
        suffix = name.lower() if len(name) == 1 else name.upper()
        if not hasattr(pygame, f"K_{suffix}"):
            raise ValueError(f"未知按键名: {name}")
        codes.append(getattr(pygame, f"K_{suffix}"))
    return frozenset(codes)


def _axis(held, positive: frozenset[int], negative: frozenset[int]) -> float:
    p = any(held[k] for k in positive)
    n = any(held[k] for k in negative)
    return float(p) - float(n)


class Game:
    def __init__(self, settings: dict, tilemap, map_cfg: dict, renderer=None):
        self.settings = settings
        self.tilemap = tilemap
        self.map_cfg = map_cfg
        self.renderer = renderer
        self.keys = {action: _key_codes(names) for action, names in settings["keys"].items()}
        self.reset()

    def reset(self) -> None:
        """按地图配置重建玩家与敌人（开局 / 按 R 重开）。"""
        player_x, player_y = self.tilemap.to_pixels(self.map_cfg["player_spawn"])
        cfg = dict(self.settings["player"])
        cfg["tile_size"] = self.settings["tile_size"]  # 空中斩按「当前格+跳跃方向格」判定需要格子尺寸
        self.player = Player(cfg, player_x, player_y)
        self.enemies = []
        for spec in self.map_cfg.get("enemies", []):
            ex, ey = self.tilemap.to_pixels(spec["at"])
            cfg = self.settings["enemy"][spec["type"]]
            self.enemies.append(ENEMY_TYPES[spec["type"]](cfg, ex, ey))
        self.time = 0.0
        self.won = False

    def blocked_for(self, mover) -> Callable[[Rect], bool]:
        """mover 的行走/击退障碍判定：障碍物、河流/坑、其他存活实体。"""
        others = [b.rect for b in (self.player, *self.enemies) if b is not mover and b.alive]
        tilemap = self.tilemap

        def blocked(rect: Rect) -> bool:
            return (
                tilemap.rect_hits_solid(rect)
                or tilemap.rect_hits_gap(rect)
                or any(overlap(rect, o) for o in others)
            )

        return blocked

    def can_land_for(self, jumper) -> Callable[[Rect, Rect], bool]:
        """jumper 的跳跃校验 (path, landing) -> bool。

        飞行路径不穿障碍物（树/石头跳不过），落点整格在平地上（河流/坑只会被越过、不会落入），
        且不压到其他存活实体。
        """
        others = [b.rect for b in (self.player, *self.enemies) if b is not jumper and b.alive]
        tilemap = self.tilemap

        def can_land(path: Rect, landing: Rect) -> bool:
            return (
                not tilemap.rect_hits_solid(path)
                and tilemap.rect_on_walkable(landing)
                and not any(overlap(landing, o) for o in others)
            )

        return can_land

    def step(self, inp: InputState, dt: float) -> None:
        """推进一帧：玩家 -> 挥砍结算 -> 敌人 -> 清理与胜负。"""
        self.time += dt
        if inp.restart:
            self.reset()
            return
        player = self.player
        slash = player.update(inp, dt, self.blocked_for(player), self.can_land_for(player))
        if slash is not None:
            dx, dy = combat.FACING_VECTORS[player.facing]
            for target in combat.find_hits(slash, self.enemies):
                target.take_hit(player.damage, dx, dy)
        for enemy in self.enemies:
            enemy.update(dt, self.blocked_for(enemy))
        self.enemies = [e for e in self.enemies if not e.removed]
        self.won = not self.enemies

    def run(self, screen) -> None:
        """主循环：事件 -> 输入快照 -> step -> 渲染。关窗或 ESC 退出。"""
        clock = pygame.time.Clock()
        keys = self.keys
        inp = InputState()
        fps = self.settings["fps"]
        running = True
        while running:
            inp.attack = inp.jump = inp.restart = False
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    running = False
                elif ev.type == pygame.KEYDOWN:
                    if ev.key == pygame.K_ESCAPE:
                        running = False
                    elif ev.key in keys["attack"]:
                        inp.attack = True
                    elif ev.key in keys["jump"]:
                        inp.jump = True
                    elif ev.key in keys["restart"]:
                        inp.restart = True
            if not running:
                break
            held = pygame.key.get_pressed()
            inp.move_x = _axis(held, keys["right"], keys["left"])
            inp.move_y = _axis(held, keys["down"], keys["up"])
            dt = min(clock.tick(fps) / 1000.0, MAX_FRAME_DT)
            self.step(inp, dt)
            if self.renderer is not None:
                self.renderer.draw(screen, self)
            pygame.display.flip()
