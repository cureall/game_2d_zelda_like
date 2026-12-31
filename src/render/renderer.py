"""渲染层：地图缓存、实体与 HUD 绘制。只有本模块和 core 层允许 import pygame。

Phase 1 没有美术素材，全部用几何图形程序化绘制；后续接入精灵图时只改本模块。
"""

import math

import pygame

from src.systems.combat import FACING_VECTORS

# ---- 调色板（RGB）----
GRASS_A, GRASS_B = (104, 168, 62), (96, 158, 56)
GRASS_BLADE = (72, 132, 48)
TREE_DARK, TREE_LIGHT, TRUNK = (34, 92, 48), (52, 128, 64), (110, 72, 40)
ROCK, ROCK_LIGHT = (130, 136, 142), (176, 182, 188)
WATER, WATER_LIGHT = (52, 112, 196), (120, 170, 230)
PIT, PIT_RIM = (28, 22, 34), (70, 54, 86)
SHADOW = (0, 0, 0, 70)  # 跳跃时留在地面的投影
SKIN, HAIR, TUNIC, TUNIC_DARK = (240, 196, 150), (196, 120, 48), (60, 150, 70), (40, 112, 56)
STUMP, STUMP_TOP, STUMP_RING = (120, 80, 42), (176, 126, 74), (132, 88, 50)
WHITE, BLACK = (255, 255, 255), (0, 0, 0)
SLASH = (255, 250, 200)
PANEL = (12, 16, 20)
TEXT = (230, 230, 230)
GOLD = (255, 220, 90)
HP_HIGH, HP_MID, HP_LOW = (90, 220, 90), (240, 200, 60), (240, 80, 60)
HP_BG = (80, 20, 20)

# 中文字体候选（pygame fontconfig 名），都没有时回退到内置字体
CJK_FONTS = ("microsoftyahei", "msyh", "simhei", "dengxian", "notosanscjksc", "wenquanyimicrohei")


def _font(size: int) -> pygame.font.Font:
    for name in CJK_FONTS:
        path = pygame.font.match_font(name)
        if path:
            return pygame.font.Font(path, size)
    return pygame.font.Font(None, size)


def _lerp_angles(a: float, b: float, n: int) -> list[float]:
    return [a + (b - a) * i / (n - 1) for i in range(n)] if n > 1 else [a]


class Renderer:
    def __init__(self, settings: dict, tilemap):
        self.settings = settings
        self.tilemap = tilemap
        self.ground = self._build_ground()
        self.font_help = _font(16)
        self.font_big = _font(30)
        self.font_sub = _font(18)

    # ---------- 每帧 ----------
    def draw(self, screen: pygame.Surface, game) -> None:
        screen.blit(self.ground, (0, 0))
        for enemy in game.enemies:
            self._draw_enemy(screen, enemy)
        self._draw_player(screen, game.player, game.time)
        self._draw_slash(screen, game.player)
        self._draw_hud(screen, game)

    # ---------- 地图（只在启动时画一次）----------
    def _build_ground(self) -> pygame.Surface:
        ts = self.tilemap.tile_size
        surf = pygame.Surface((self.tilemap.width, self.tilemap.height))
        for ty, row in enumerate(self.tilemap.rows):
            for tx, ch in enumerate(row):
                x, y = tx * ts, ty * ts
                color = GRASS_A if (tx + ty) % 2 == 0 else GRASS_B
                pygame.draw.rect(surf, color, (x, y, ts, ts))
                if ch == ".":
                    self._draw_grass_blades(surf, x, y, tx, ty)
                elif ch == "T":
                    self._draw_tree(surf, x, y, ts)
                elif ch == "R":
                    self._draw_rock(surf, x, y, ts)
                elif ch == "~":
                    self._draw_water(surf, x, y, ts)
                elif ch == "o":
                    self._draw_pit(surf, x, y, ts, self.tilemap.tile_at(tx, ty - 1) != "o")
        return surf

    @staticmethod
    def _draw_grass_blades(surf, x, y, tx, ty) -> None:
        # 用坐标哈希决定草簇位置，保证每次启动画面一致
        h = (tx * 73856093 ^ ty * 19349663) % 100
        if h < 70:
            return
        ox, oy = h % 20 + 4, (h // 7) % 18 + 8
        for i in range(3):
            bx = x + ox + i * 4
            pygame.draw.line(surf, GRASS_BLADE, (bx, y + oy + 6), (bx + (i - 1) * 2, y + oy), 2)

    @staticmethod
    def _draw_tree(surf, x, y, ts) -> None:
        cx = x + ts // 2
        pygame.draw.rect(surf, TRUNK, (cx - 4, y + ts - 12, 8, 12))
        pygame.draw.circle(surf, TREE_DARK, (cx, y + 14), 14)
        pygame.draw.circle(surf, TREE_LIGHT, (cx - 3, y + 11), 9)

    @staticmethod
    def _draw_rock(surf, x, y, ts) -> None:
        pygame.draw.ellipse(surf, ROCK, (x + 3, y + 9, ts - 6, ts - 13))
        pygame.draw.ellipse(surf, ROCK_LIGHT, (x + 8, y + 12, 10, 6))

    @staticmethod
    def _draw_water(surf, x, y, ts) -> None:
        pygame.draw.rect(surf, WATER, (x, y, ts, ts))
        for oy in (9, 23):  # 两道波浪线；首尾同高，相邻瓦片横向无缝衔接
            pts = [(x, y + oy), (x + 8, y + oy - 2), (x + 16, y + oy), (x + 24, y + oy - 2), (x + ts, y + oy)]
            pygame.draw.lines(surf, WATER_LIGHT, False, pts, 2)

    @staticmethod
    def _draw_pit(surf, x, y, ts, open_above: bool) -> None:
        pygame.draw.rect(surf, PIT, (x, y, ts, ts))
        if open_above:  # 上方不是坑时露出对侧坑壁，制造深度感
            pygame.draw.rect(surf, PIT_RIM, (x, y, ts, 7))

    # ---------- 实体 ----------
    def _draw_player(self, screen, p, time: float) -> None:
        x, y, w, h = round(p.x), round(p.y), p.w, p.h
        if p.jumping:  # 跳跃中：投影留在地面，身体沿抛物线抬起
            shadow = pygame.Surface((w, 6), pygame.SRCALPHA)
            pygame.draw.ellipse(shadow, SHADOW, (0, 0, w, 6))
            screen.blit(shadow, (x, y + h - 5))
            y -= round(p.air_height)
        elif p.moving and int(time * 8) % 2:  # 走路上下起伏
            y -= 1
        pygame.draw.rect(screen, TUNIC, (x + 2, y + 12, w - 4, h - 12))  # 身体
        pygame.draw.rect(screen, TUNIC_DARK, (x + 2, y + h - 6, w - 4, 6))  # 下摆
        pygame.draw.rect(screen, SKIN, (x + 3, y + 5, w - 6, 9))  # 脸
        pygame.draw.rect(screen, HAIR, (x + 2, y + 1, w - 4, 5))  # 头发
        pygame.draw.rect(screen, HAIR, (x + 2, y + 4, 3, 5))
        pygame.draw.rect(screen, HAIR, (x + w - 5, y + 4, 3, 5))
        if p.facing == "up":
            pygame.draw.rect(screen, HAIR, (x + 3, y + 5, w - 6, 9))  # 后脑勺
        else:
            eye_xs = {"down": (7, 13), "left": (5, 10), "right": (12, 17)}[p.facing]
            for ex in eye_xs:
                pygame.draw.rect(screen, BLACK, (x + ex, y + 9, 2, 3))

    def _draw_slash(self, screen, p) -> None:
        phase = p.slash_phase
        if phase is None:
            return
        if p.attack_midair:
            # 空中斩：按下当帧就亮出完整刀光，滞空期间常亮，收招期淡出（画面仍恒画身前）
            if phase == "recovery":
                u = min(1.0, (p.attack_t - p.windup - p.active) / p.recovery)
                sweep, alpha = 1.0, 130 * (1.0 - u)
            else:  # windup / active：不播扫掠动画，直接完整刀光
                sweep, alpha = 1.0, 230
        elif phase == "active":  # 地面刀判定期：扇形从一侧扫到另一侧
            u = min(1.0, (p.attack_t - p.windup) / p.active)
            sweep, alpha = u, 230 - 100 * u
        elif phase == "recovery":  # 收招期：完整扇形淡出，让刀光多停留一会
            u = min(1.0, (p.attack_t - p.windup - p.active) / p.recovery)
            sweep, alpha = 1.0, 130 * (1.0 - u)
        else:  # 地面刀前摇：暂不显示刀光
            return
        r_out, r_in = p.reach + 14.0, 8.0
        dx, dy = FACING_VECTORS[p.facing]
        half = math.radians(70)
        a0 = math.atan2(dy, dx) - half
        a1 = a0 + 2 * half * sweep
        size = math.ceil(r_out * 2)
        arc = pygame.Surface((size, size), pygame.SRCALPHA)
        outer = [(r_out + r_out * math.cos(a), r_out + r_out * math.sin(a)) for a in _lerp_angles(a0, a1, 12)]
        inner = [(r_out + r_in * math.cos(a), r_out + r_in * math.sin(a)) for a in _lerp_angles(a1, a0, 12)]
        pygame.draw.polygon(arc, (*SLASH, int(alpha)), outer + inner)
        pygame.draw.lines(arc, (*WHITE, min(255, int(alpha) + 25)), False, outer, 2)
        air = round(p.air_height)  # 滞空时刀光随身体一起抬高，贴着身体画在身前
        screen.blit(arc, (round(p.x + p.w / 2 - r_out), round(p.y + p.h / 2 - r_out - air)))

    def _draw_enemy(self, screen, e) -> None:
        opacity = e.opacity
        if opacity <= 0.0:
            return
        w, h = e.w, e.h
        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.rect(surf, STUMP, (0, 7, w, h - 7))  # 桩身
        pygame.draw.rect(surf, STUMP_RING, (4, 16, 3, 10))  # 树皮裂纹
        pygame.draw.rect(surf, STUMP_RING, (w - 8, 12, 3, 14))
        pygame.draw.ellipse(surf, STUMP_TOP, (0, 0, w, 16))  # 顶面
        pygame.draw.ellipse(surf, STUMP_RING, (5, 4, w - 10, 8), 1)  # 年轮
        pygame.draw.ellipse(surf, STUMP_RING, (9, 6, w - 18, 4), 1)
        if e.flash_t > 0.0:
            pygame.draw.rect(surf, (*WHITE, 170), (0, 0, w, h))  # 受击闪白
        if opacity < 1.0:
            surf.set_alpha(int(255 * opacity))  # 死亡淡出
        screen.blit(surf, (round(e.x), round(e.y)))
        if e.alive:
            self._draw_hp_bar(screen, e)

    @staticmethod
    def _draw_hp_bar(screen, e) -> None:
        x, y, w = round(e.x), round(e.y) - 8, e.w
        ratio = e.hp / e.max_hp
        color = HP_HIGH if ratio > 0.5 else HP_MID if ratio > 0.25 else HP_LOW
        pygame.draw.rect(screen, BLACK, (x - 1, y - 1, w + 2, 6))
        pygame.draw.rect(screen, HP_BG, (x, y, w, 4))
        pygame.draw.rect(screen, color, (x, y, round(w * ratio), 4))

    # ---------- HUD ----------
    def _draw_hud(self, screen, game) -> None:
        hud = self.settings["hud"]
        lines = hud["help_lines"]
        texts = [self.font_help.render(line, True, TEXT) for line in lines]
        panel = pygame.Surface((max(t.get_width() for t in texts) + 24, 14 + 22 * len(lines)), pygame.SRCALPHA)
        panel.fill((*PANEL, 170))
        screen.blit(panel, (12, 12))
        for i, text in enumerate(texts):
            screen.blit(text, (24, 20 + 22 * i))

        if not game.won:
            return
        text = self.font_big.render(hud["victory_text"], True, GOLD)
        sub = self.font_sub.render(hud["victory_sub"], True, TEXT)
        sw = screen.get_width()
        box = pygame.Surface((max(text.get_width(), sub.get_width()) + 48, 100), pygame.SRCALPHA)
        box.fill((*PANEL, 190))
        bx, by = (sw - box.get_width()) // 2, screen.get_height() // 2 - 50
        screen.blit(box, (bx, by))
        screen.blit(text, ((sw - text.get_width()) // 2, by + 16))
        screen.blit(sub, ((sw - sub.get_width()) // 2, by + 58))
