# CLAUDE.md — 2D 塞尔达like 个人游戏项目

> 个人非商用项目。Windows PC 优先，Python 技术栈，不使用游戏引擎（Godot/Unity 等）。

## 项目定位

2D 版「旷野之息 + 王国之泪」like 动作游戏。
核心玩法：主角近战砍怪 + **元素系统**（风/火/电/冰）与环境、怪物交互（火烧草蔓延、电遇水导电、冰冻水面/怪物等）。

## 技术选型（已定，勿轻易更换）

- **游戏库**: `pygame-ce`（社区增强版，不用原版 pygame）
- **Python**: 3.11+
- **原则**: 游戏逻辑（实体/状态机/元素反应）与渲染分离；元素反应规则用配置驱动（YAML 反应表），不硬编码在逻辑里
- **元素反应表示例**: `fire + grass → burning`，`electric + water → conduct`，`ice + water → frozen_surface`

## 目录结构约定

```
game_2d_zelda_like/
├── CLAUDE.md          # 本文件，项目规范
├── .gitignore         # 初始化时创建
├── main.py            # 唯一入口：python main.py
├── conftest.py        # pytest 根标记，保证测试里 import src.xxx 可用
├── config/            # 配置驱动（YAML）
│   ├── elements.yaml  #   元素反应表（Phase 3 起）
│   ├── settings.yaml  #   分辨率、键位、帧率、玩家/敌人数值、HUD 文案
│   └── map_demo.yaml  #   ASCII 瓦片地图 + 地形分类（solid / gap）+ 实体出生点
├── src/               # 游戏代码（包结构，import 用 src.xxx）
│   ├── core/          #   游戏循环、场景管理、事件（game.py，可 import pygame）
│   ├── entities/      #   玩家、怪物、NPC（实体 + 状态机，纯逻辑）
│   ├── systems/       #   碰撞、元素反应、战斗判定（逻辑层，不碰渲染）
│   ├── world/         #   地图、瓦片、摄像机
│   └── render/        #   精灵绘制、粒子、动画（渲染层，renderer.py）
├── assets/            # 美术资源（Phase 1 暂无，全部程序化绘制）
│   ├── sprites/       #   精灵图（命名: <角色>_<动作>_<帧号>.png，如 player_attack_0.png）
│   ├── tiles/         #   地形瓦片
│   └── sfx/           #   音效
├── data/              # 运行时存档（.gitignore 排除）
├── tests/             # pytest 测试，重点测 systems/（纯逻辑可单测）
├── scratch/           # 临时实验脚本，验证完即删，不留垃圾
└── docs/              # 设计笔记（玩法设计、元素反应文档）
```

**放置规则**：
- 纯游戏逻辑（判定、反应、AI）只进 `src/systems/`，禁止 import pygame（保证可单测、可换渲染层）
- 实体层（`src/entities/`）与地图（`src/world/`）同样保持纯逻辑：只做状态机与数值，不碰 pygame
- 渲染相关代码只进 `src/render/` 和各实体的 draw 方法
- 渲染器通过 `Renderer(settings, tilemap)` 读实体状态画图；`Game(..., renderer=None)` 时纯逻辑可跑，用于集成测试
- 矩形统一用 `(x, y, w, h)` 四元组，禁止在逻辑层使用 pygame.Rect
- 临时实验脚本放 `scratch/`，验证完即删，不留垃圾

## 地形与跳跃（Phase 1 内，原型单场景）

地形四大类，由 `map_demo.yaml` 顶层键声明，未声明的字符一律视为平地：

| 类别 | 配置键 | ASCII | 行走 | 跳跃（K） |
|---|---|---|---|---|
| 平地（草地；今后的楼梯/房间/城堡与地牢地面都归此类） | 默认 | `.` | 可走 | 可起跳、可落地 |
| 河流 / 坑道 | `gap: ["~", o]` | `~` `o` | 不可走入、不可走出 | 仅 1 格宽可跳过；≥2 格宽跳不过 |
| 障碍物（树、石头等） | `solid: [T, R]` | `T` `R` | 不可走入、不可走出 | 无效：不能越过、不能落入 |

- `TileMap(rows, tile_size, solid, gap)` 提供三类查询：`is_solid` / `is_gap` / `is_walkable`（越界视为障碍物）。**YAML 里 `~` 是 null 字面量，写键/值时必须加引号 `"~"`**
- 行走与击退的阻挡 = `rect_hits_solid(rect) or rect_hits_gap(rect)`；落点校验 = `rect_on_walkable(rect)`（覆盖到的每一格都是平地）
- 跳跃是**起跳时一次性校验、随后原子到位**的固定距离跳，方向 = 当前朝向（四向，斜向输入仍沿朝向轴）：
  - 路径包围盒（起跳矩形 ∪ 落点矩形）不含障碍物 → 障碍物永远跳不过
  - 落点矩形整格在平地上、且不压到其他存活实体 → 河流/坑道只会被越过，不会被落入
  - 校验不通过则**不起跳**（不做半跳/撞墙）。由此保证玩家任何时候都站在平地上，不需要「掉进去就重启」的兜底
- 跳距约束：`身体尺寸 + tile_size ≤ jump_distance < 身体尺寸 + 2×tile_size`（取横向/纵向中较严的一侧），即 1 格宽能跳过、2 格宽跳不过。`tests/test_game.py` 对真实 settings 有回归守卫，改 `jump_distance` 前先看这里
- 逻辑层契约：`Player.update(inp, dt, blocked, can_jump)`，`can_jump(path, landing) -> bool` 由 `Game.can_land_for(mover)` 提供；挥砍中不能起跳
- **空中斩**：跳跃中也能随时出刀——按下**当帧**立即出刀并立即后台判定，跳跃照常飞完（两动作并行）：
  - 判定区 = 攻击者**当前覆盖到的格子 + 沿跳跃方向再推进一格**（`combat.jump_slash_box`，按格对齐、贴边不算覆盖；`tile_size` 由 `Game.reset` 注入玩家配置）；画面刀光**恒画身前**，判定区只在后台用
  - 画面：空中斩不播扫掠动画，按下即亮完整刀光，滞空期间常亮、落地后随收招淡出、刀光跟随 `air_height` 抬高
  - 出刀间隔与地面完全一致：同一 `attack_t` 计满 windup+active+recovery 才能出下一刀（走路/停止/跳跃都一样）；空中斩在按下帧已判定，落地后**不补发**地面判定框（`Player.attack_midair` 标记本刀是否起手于空中）
- `Player.air_height` 是抛物线离地高度（仅渲染用）；渲染层画地面投影 + 身体上移

## 开发阶段（MVP 优先，砍非核心）

1. **Phase 0**: 仅规范 ✅
2. **Phase 1（当前，已可玩）**: 最小可玩 demo — 一个地图、主角移动+挥砍+跳跃、地形四大类、一个木桩怪、血量与死亡
   - 已完成：WASD/方向键四向移动（斜向归一化、贴墙滑动）、J/空格挥砍（前摇→判定→收招，刀光扫过+淡出；跳跃中也可随时出刀，空中斩规则见「地形与跳跃」）、K 跳跃（起跳校验，可越过 1 格宽的河流/坑）、地形：平地 / 河流 `~` / 坑 `o` / 障碍物 `T` `R`（规则见「地形与跳跃」）、木桩怪受击闪白+击退+头顶血条+死亡淡出、R 重开、ESC 退出
   - 待办：接入真实精灵图替换程序化绘制；手感调参（数值都在 settings.yaml）
3. **Phase 2**: 单元素（火）闭环 — 火焰、可燃草地、蔓延、火烧怪
4. **Phase 3**: 其余元素（风/电/冰）+ 反应表配置化
5. **Phase 4**: 地图扩展（摄像机跟随、大地图）、存档

明确不做（MVP 砍掉）：联机、Mod 支持、移动端、复杂剧情系统。

## 验证命令

```bash
# 语法检查（改动后必跑）
python -m py_compile main.py
python -m compileall src -q

# 自动化测试（纯逻辑单测 + Game 集成 + 无头渲染冒烟，不弹窗）
python -m pytest tests/ -q

# 运行游戏（人工验证）
python main.py
```

## 工程纪律

- 所有文件 UTF-8 编码；读取用 `encoding='utf-8'`
- 小步改动，复用现有风格；大改动先出方案确认
- 密钥不进代码（本项目暂无密钥需求）
- 素材版权：assets/ 内素材须为自制或可商用免费素材（CC0 等），非商用也不例外
- 第三方库新增需先记录到本文件「依赖」节，再 pip install

## 依赖（新增时更新此处）

- pygame-ce 2.5.9（全局已安装，`pip show pygame-ce` 可查；与原版 pygame 同包名 `pygame`，不要在全局再 pip install 原版覆盖它）
- pyyaml（已安装，配置解析）
- pytest（已安装，单元测试）
