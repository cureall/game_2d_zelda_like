
# 项目概述

2D版旷野之息融合王国之泪的zelda like游戏。规范以 `CLAUDE.md` 为准，本文件只记录概要。

---
# 需求

见 CLAUDE.md「开发阶段」。当前：Phase 1 最小可玩 demo 已完成（移动 + 挥砍 + K 跳跃 + 地形四大类 + 砍死木桩怪）。

---
# 设计

## 文件结构

见 CLAUDE.md「目录结构约定」。

## 架构设计

逻辑与渲染分离：
- `src/systems`、`src/entities`、`src/world` 是纯逻辑，不 import pygame，可直接单测
- `src/core`（游戏循环）与 `src/render`（画图）是唯一接触 pygame 的地方
- 数据流：键盘 → `InputState` 快照 → `Game.step` → 实体状态机 → systems 判定 → `Renderer` 画图
- 数值、键位、地图都在 `config/*.yaml`，代码里不硬编码
- 地形四大类与跳跃规则见 CLAUDE.md「地形与跳跃」

---
# 开发说明

## 依赖

- pygame-ce 2.5.9（全局已安装）
- pyyaml、pytest

## 运行方式

- 双击 `start.bat`，或 `python main.py`
- 测试：`python -m pytest tests/ -q`

