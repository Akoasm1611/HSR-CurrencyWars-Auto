# -*- coding: utf-8 -*-
"""项目常量与游戏界面坐标（相对游戏客户区，0~1）。"""
from __future__ import annotations

import sys
from pathlib import Path

APP_NAME = "HRS工具箱"
APP_VERSION = "1.0.0"

# 源码运行时 BASE_DIR 是项目根；PyInstaller 打包后是 exe 所在目录。
# 这样 exe 被移到桌面/下载目录后，logs 和 settings.json 仍然写在 exe 旁边。
IS_FROZEN = bool(getattr(sys, "frozen", False))
BASE_DIR = (
    Path(sys.executable).resolve().parent
    if IS_FROZEN
    else Path(__file__).resolve().parent.parent
)
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", BASE_DIR)) if IS_FROZEN else BASE_DIR
VENDOR_DIR = RESOURCE_DIR / "vendor"

# 仅保留当前一轮的日志；启动时清空旧的，避免图片/OCR 文本越积越多。
LOG_DIR = BASE_DIR / "logs"
CURRENT_LOG_DIR = LOG_DIR / "current"
DIAGNOSE_LOG_DIR = LOG_DIR / "diagnose"
SETTINGS_FILE = BASE_DIR / "settings.json"
# 账号工作台：角色快照缓存与米游社会话（DPAPI 加密，只存本机）。
ACCOUNT_CACHE_FILE = BASE_DIR / "account_cache.json"
ACCOUNT_SESSION_FILE = BASE_DIR / "account_session.dat"
BACKGROUND_DIR = BASE_DIR / "backgrounds"

# 目标类型
TARGET_ENVIRONMENT = "environment"
TARGET_STRATEGY = "strategy"
TARGET_ANY = "any"

TARGET_TYPE_LABELS = {
    TARGET_ENVIRONMENT: "投资环境（开局三选一）",
    TARGET_STRATEGY: "投资策略（局内三选一）",
    TARGET_ANY: "两者都识别",
}

# 当前游戏图鉴「全部投资环境 [72/72]」逐项核对（按图鉴顺序，V4.7）。
# 目标输入框仍允许自由输入，方便未来版本改名后先临时使用。
ENVIRONMENTS = [
    "火药味", "特权阶级", "增发货币", "深井角斗场", "经济过热", "二手市场", "人身意外险",
    "过剩经费", "人才引进", "彩虹时代", "黄金时代", "白银时代", "蓝海", "轮岗",
    "三星佩佩", "粗星佩佩", "战争边疆", "劳务派遣合同", "经济严重过热", "长线利好", "人才下沉",
    "联席决策", "头彩", "尾彩", "红钻贵族", "蓝钻贵族", "英雄登场", "命运礼物",
    "银·金·彩", "战力提升", "战力飙升", "成功经验", "人才储备", "进化算法", "敌后破坏",
    "策略大师", "提前登场", "刷刷刷", "光环采购", "青梅牛马", "仙舟舰队邀请", "奇兽花园邀请",
    "幻月游戏邀请", "星间旅人邀请", "开拓银轨邀请", "星核猎手邀请", "小小巨人邀请",
    "梦境交织邀请", "黄金大饭店邀请", "追击邀请", "持续伤害邀请", "群攻邀请", "连击邀请",
    "击破邀请", "召唤邀请", "欢愉邀请", "反击邀请", "能量邀请", "仙舟舰队概念股",
    "奇兽花园概念股", "幻月游戏概念股", "开拓银轨概念股", "千星商会概念股", "追击概念股",
    "持续伤害概念股", "群攻概念股", "连击概念股", "击破概念股", "召唤概念股",
    "欢愉概念股", "反击概念股", "能量概念股",
]

# 一些用户会输入/OCR 会输出的别称。归一化会去掉标点，这里只补充确实不同的写法。
TARGET_ALIASES = {
    "银金彩": "银·金·彩",
    "银 金 彩": "银·金·彩",
}

# 词缀/敌方词条。这里只作为下拉联想和页内固定提示，输入框可自由添加当前版本的新词缀。
# 玩法里选中的是“需要规避的词缀”：出现任意一条即重开。
AFFIXES = [
    "首领强化", "随从强化", "第一位面强化", "第二位面强化", "第三位面强化",
    "侵蚀·随从强化", "侵蚀·第一位面强化", "侵蚀·第二位面强化", "侵蚀·第三位面强化",
    "沉重脚步", "额外打击", "一鼓作气", "霸凌弱者", "前台熄火", "后台熄火",
    "软弱无力", "决战在即", "战个痛快", "冷冻冬眠", "榜样激励", "免死金牌",
    "忍无可忍", "正当防卫", "能量逃逸", "重症难题", "净化身心", "同步行动", "永久创伤",
    "应激反应", "丢失幸运", "灼热轰炸", "时间刺客", "忽快忽慢", "坠入陷阱", "紧急止血",
    "成长的烦恼", "变宝为废", "开局不利", "区别对待", "库藏生锈", "过热保护", "破而后立",
    "追忆时耗", "笑面可惩", "重复熄火", "兵临城下", "小队生命刺客", "恶意狂化", "霸占舞台",
    "融资危机", "供不应求", "吸星魔王", "复仇心切",
]

# 用于识别“词缀页面”的固定文字。真正的命中仍以用户选择的词缀为准。
# 优先使用页面固定标签“敌人难度”；下列词条只在其下方页内辅助判断。
AFFIX_SCREEN_HINTS = [
    "敌人难度", "首领强化", "随从强化", "第一位面强化", "沉重脚步",
    "额外打击", "一鼓作气", "免死金牌", "同步行动", "能量逃逸", "忍无可忍",
]

# 这些投资环境会触发额外选择/额外流程，默认选择时尽量避开。
ENVIRONMENT_AVOID = [
    "蓝海", "蓝嗨", "蓝烸", "蓝塰",
]

# 这些投资策略会立刻再开一次选择，默认选择时尽量避开。
STRATEGY_AVOID = ["远见", "黄金投资", "白银投资", "轮回不止"]

# 常用策略名，仅用于 GUI 输入联想；目标输入框允许自由输入任意策略名。
STRATEGY_HINTS = [
    "轮回不止", "黑塔纪元", "飞光·映月", "砂里淘金", "本姑娘就是罗刹",
    "采购专员", "采购专员·金", "采购专员·银", "采购专员·彩",
    "白银投资", "黄金投资", "彩虹期货", "彩虹期货+", "远见",
    "黄金期货", "黄金期货+", "全都要", "全都要·金", "全都要·彩",
    "人才下沉", "火药味", "头彩", "银·金·彩", "长线利好", "蓝海",
]

# 三张卡片的点击安全点（相对客户区）。
ENV_CARD_POINTS = [(0.23, 0.38), (0.50, 0.38), (0.77, 0.38)]
STRATEGY_CARD_POINTS = [(0.24, 0.455), (0.50, 0.455), (0.76, 0.455)]

# 确认按钮兜底点
ENV_CONFIRM_POINT = (0.565, 0.91)
STRATEGY_CONFIRM_POINT = (0.50, 0.91)

# 其他固定兜底点
BLANK_CONTINUE_POINT = (0.50, 0.58)
EXIT_MENU_POINT = (0.035, 0.055)
SETTLEMENT_FALLBACK_POINT = (0.39, 0.69)
BOTTOM_CENTER_POINT = (0.50, 0.829)

# 每个位面策略刷新按钮（对应左 / 中 / 右三张卡）。
STRATEGY_REFRESH_POINTS = [(0.203, 0.795), (0.50, 0.795), (0.724, 0.795)]

# OCR 与匹配参数
OCR_MIN_CONFIDENCE = 0.25
TARGET_SCORE = 0.84
BUTTON_SCORE = 0.78
AVOID_SCORE = 0.84
CARD_TITLE_Y_MAX = 0.50

# 流程超时（秒）
TIMEOUT_START_READY = 35.0
TIMEOUT_CHOICE_SCREEN = 30.0
TIMEOUT_BOARD = 75.0
TIMEOUT_SETTLEMENT_DIALOG = 20.0
TIMEOUT_RETURN_HOME = 40.0
F8_VK = 0x77

