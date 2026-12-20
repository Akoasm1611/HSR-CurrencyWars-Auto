# 排轴求解器数据表（schema v1.0.0 / data_version 2026.12.20-stage0）

本目录是**全角色池** schema 的版本化数据仓库；`docs/SOLVER_SCHEMA.md` 是字段/ID/来源/版本规则的正式文档。

当前第一里程碑仅填 4 个角色行（姬子 1003 / 停云 1202 / 布洛妮娅 1101 / 娜塔莎 1105）及已装备的 4 个光锥、2 个遗器套和 1 个确定性敌人 fixture；其余角色/装备按需追加，不修改程序结构。

## 来源与许可

- 角色技能、行迹、星魂、光锥叠影、遗器套引用自 **Mar-7th/StarRailRes**（AGPL-3.0），commit `03907e798b46f9eb109a1f882055cdf49ce3d374`（2026-11-11），`index_new/cn` 下：`characters.json`、`character_skills.json`、`character_skill_trees.json`、`character_ranks.json`、`light_cones.json`、`light_cone_ranks.json`、`relic_sets.json`。每条记录内 `source` 带文件 sha256/record_id/URL。
- 通用能量恢复值（普攻20/战技30/终结技5）参考 HoYoWiki Energy：<https://wiki.hoyolab.com/pc/hsr/entry/1246?lang=en-us>，在各技能 `energy_gain_source` 标注；能量上限来自 `characters.json` 的 `max_sp`。
- `training_v1` 敌人是 hand-authored milestone fixture（非官方敌人数据），其 `source.type` 已标注。
- 游戏名称、技能与数值归其权利人所有；本项目求解器代码/数据结构为原创，仅作来源可追溯的数据引用。
