# -*- coding: utf-8 -*-
"""离线排轴求解器（阶段 0+1：数据契约、状态与战斗模拟器）。

求解器运行时不调用 LLM、不联网；后续求解器与自动战斗基线将复用同一套
BattleSimulator / BattleState / DamageEngine。当前阶段不包含搜索与自动战斗基线。
"""
from .schema import *  # noqa: F401,F403
