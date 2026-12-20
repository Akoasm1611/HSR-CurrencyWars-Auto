# 第三方组件与数据说明

本项目内部使用的第三方组件/数据：

- **PySide6-Essentials 6.12.1 / shiboken6 6.12.1 / Qt 6.12.1** — v4 GPU UI 使用的 Qt for Python 绑定与 Qt Quick/QML 运行时；Qt for Python 为 LGPLv3，Qt 为 LGPLv3（部分模块另有许可）；源码与许可证：<https://www.qt.io/qt-for-python>、<https://doc.qt.io/qt-6/licensing.html>、<https://code.qt.io/cgit/pyside/pyside-setup.git/>。已随 `vendor/` 解压，Qt 的 LGPL 合规再分发请保留本说明与相关许可文本。
- **qrcode 8.3.1** — 二维码生成库（BSD-3-Clause），源码：<https://github.com/lincolnloop/python-qrcode>。
- **pystray 0.19.5** — 系统托盘图标库（LGPLv3），源码：<https://github.com/moses-palmer/pystray>；依赖 **six**（MIT）。
- **StarRailRes** — `assets/miyoushe_index.json` 的角色命途/属性、遗器套装与部位索引由 Mar-7th/StarRailRes 的 `index_new/cn` 数据提取为最小字段；排轴求解器数据表 `hsrbot/solver/data/*.json` 的里程碑 4 角色技能/行迹/星魂、已装备光锥叠影、遗器套效果同样引用 StarRailRes（commit `03907e798b46f9eb109a1f882055cdf49ce3d374`，AGPL-3.0），每块附来源与 sha256。通用能量恢复参考 HoYoWiki Energy 页面。StarRailRes 使用 GNU Affero General Public License v3.0 (AGPL-3.0)：<https://github.com/Mar-7th/StarRailRes>。如再分发，请保留此说明及上游许可证/源码链接。
- **CustomTkinter**、**darkdetect** — 已随 `vendor/` 解压的开源界面/主题库，见各自仓库许可证。
- **RapidOCR / onnxruntime / OpenCV / numpy / Pillow** — OCR 运行依赖，见各项目许可证。

米游社扫码登录协议与星穹铁道战绩字段的社区公开参考（未直接打包其完整代码）：

- UIGF-org/mihoyo-api-collect：<https://github.com/UIGF-org/mihoyo-api-collect>
- seriaati/genshin.py（MIT）：<https://github.com/seriaati/genshin.py>
- miao-plugin：<https://github.com/yoimiya-kokomi/miao-plugin>

非官方工具；相关游戏名称、角色名和商标归其权利人所有。
