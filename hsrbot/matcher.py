# -*- coding: utf-8 -*-
"""OCR 文本归一化、模糊匹配、卡片列定位与刷新次数解析。"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .config import (
    AVOID_SCORE,
    BUTTON_SCORE,
    CARD_TITLE_Y_MAX,
    TARGET_SCORE,
)
from .ocr import OcrItem, Screen


def normalize(text: str) -> str:
    """只保留文字和数字，去掉空格、标点、符号并转小写。"""
    if not text:
        return ""
    return "".join(ch.lower() for ch in str(text) if ch.isalnum())


def levenshtein(left: str, right: str) -> int:
    if left == right:
        return 0
    if not left:
        return len(right)
    if not right:
        return len(left)
    previous = list(range(len(right) + 1))
    for i, lch in enumerate(left, 1):
        current = [i]
        for j, rch in enumerate(right, 1):
            cost = 0 if lch == rch else 1
            current.append(min(
                previous[j] + 1,
                current[j - 1] + 1,
                previous[j - 1] + cost,
            ))
        previous = current
    return previous[-1]


def similarity(left: str, right: str) -> float:
    if not left and not right:
        return 1.0
    if not left or not right:
        return 0.0
    return 1.0 - levenshtein(left, right) / max(len(left), len(right))


def match_score(text: str, target: str) -> float:
    """返回 0~1 的匹配分。包含目标时直接为 1。"""
    nt, ntarget = normalize(text), normalize(target)
    if not nt or not ntarget:
        return 0.0
    if ntarget in nt:
        return 1.0
    # 两字词不做滑窗，避免“蓝海”命中“海蓝”之类的噪声。
    if len(ntarget) <= 2:
        return similarity(nt, ntarget) if len(nt) == len(ntarget) else 0.0
    if len(nt) <= len(ntarget):
        return similarity(nt, ntarget)
    best = 0.0
    min_size = max(1, len(ntarget) - 1)
    max_size = min(len(nt), len(ntarget) + 2)
    for size in range(min_size, max_size + 1):
        for start in range(0, len(nt) - size + 1):
            score = similarity(ntarget, nt[start:start + size])
            if score > best:
                best = score
                if best >= 0.999:
                    return best
    return best


def matches(text: str, target: str, threshold: float = TARGET_SCORE) -> bool:
    return match_score(text, target) >= threshold


@dataclass
class ButtonHit:
    item: OcrItem
    alias: str
    score: float


@dataclass
class TargetHit:
    target: str
    column: int
    score: float
    item: OcrItem
    x: float
    y: float


@dataclass
class RefreshInfo:
    item: OcrItem
    count: int | None
    text: str


@dataclass
class WordHit:
    word: str
    item: OcrItem
    score: float


def column_for_x(screen: Screen, x: float) -> int:
    ratio = x / max(1.0, float(screen.width))
    if ratio < 1.0 / 3.0:
        return 0
    if ratio < 2.0 / 3.0:
        return 1
    return 2


def _title_items(screen: Screen, y_min: float = 0.0, y_max: float = CARD_TITLE_Y_MAX):
    for item in screen.items:
        cy = item.cy / max(1.0, float(screen.height))
        if y_min <= cy <= y_max:
            yield item


def _column_texts(screen: Screen, y_min: float = 0.0, y_max: float = CARD_TITLE_Y_MAX):
    groups: dict[int, list[OcrItem]] = {0: [], 1: [], 2: []}
    for item in _title_items(screen, y_min, y_max):
        groups[column_for_x(screen, item.cx)].append(item)
    result: dict[int, str] = {}
    for col, items in groups.items():
        items.sort(key=lambda item: (item.cy, item.x))
        result[col] = "".join(item.text for item in items)
    return result


def _skip_header(text: str) -> bool:
    compact = normalize(text)
    return compact in {
        "投资环境", "选择投资环境", "请选择投资策略", "选择投资策略", "投资策略",
        "返回备战界面", "剩余次数", "刷新次数", "确认", "确定", "刷新",
    }


def find_target(
    screen: Screen,
    target: str,
    threshold: float = TARGET_SCORE,
    y_max: float = CARD_TITLE_Y_MAX,
) -> TargetHit | None:
    """只在卡片标题区域匹配目标，避免命中下方效果描述。"""
    best: TargetHit | None = None

    def consider(item: OcrItem, score: float, column: int):
        nonlocal best
        if best is None or score > best.score:
            best = TargetHit(
                target=target,
                column=column,
                score=score,
                item=item,
                x=item.cx / max(1.0, float(screen.width)),
                y=item.cy / max(1.0, float(screen.height)),
            )

    for item in _title_items(screen, 0.08, y_max):
        if _skip_header(item.text):
            continue
        score = match_score(item.text, target)
        if score >= threshold:
            consider(item, score, column_for_x(screen, item.cx))

    # OCR 有时把“银·金·彩”拆成两行。按列拼接后再试一次。
    if best is None:
        for col, text in _column_texts(screen, 0.08, y_max).items():
            if not text or _skip_header(text):
                continue
            score = match_score(text, target)
            if score >= threshold:
                items = [it for it in _title_items(screen, 0.08, y_max)
                         if column_for_x(screen, it.cx) == col]
                if not items:
                    continue
                # 用该列置信度最高的一行做高亮定位。
                anchor = max(items, key=lambda it: it.confidence)
                consider(anchor, score, col)
    return best


def find_avoid_columns(
    screen: Screen,
    avoid_words: list[str],
    threshold: float = AVOID_SCORE,
    y_max: float = CARD_TITLE_Y_MAX,
) -> set[int]:
    blocked: set[int] = set()
    if not avoid_words:
        return blocked
    title_items = list(_title_items(screen, 0.08, y_max))
    for item in title_items:
        for word in avoid_words:
            if match_score(item.text, word) >= threshold:
                blocked.add(column_for_x(screen, item.cx))
                break
    # 处理拆行。
    for col, text in _column_texts(screen, 0.08, y_max).items():
        for word in avoid_words:
            if match_score(text, word) >= threshold:
                blocked.add(col)
                break
    return blocked


def find_button(
    screen: Screen,
    aliases: list[str],
    threshold: float = BUTTON_SCORE,
    x0: float | None = None,
    y0: float | None = None,
    x1: float | None = None,
    y1: float | None = None,
) -> ButtonHit | None:
    """按别名优先级查找按钮文字。长文本中的描述性提及会被过滤。"""
    candidates: list[ButtonHit] = []
    for alias in aliases:
        alias_norm = normalize(alias)
        if not alias_norm:
            continue
        for item in screen.items:
            if x0 is not None and item.cx / screen.width < x0:
                continue
            if x1 is not None and item.cx / screen.width > x1:
                continue
            if y0 is not None and item.cy / screen.height < y0:
                continue
            if y1 is not None and item.cy / screen.height > y1:
                continue
            item_norm = normalize(item.text)
            # 按钮文字通常不会太长；避免选择说明段落里的“确认/结算”。
            if len(item_norm) > max(8, len(alias_norm) + 8):
                continue
            score = match_score(item.text, alias)
            if score >= threshold:
                candidates.append(ButtonHit(item=item, alias=alias, score=score))
    if not candidates:
        return None
    order = {alias: index for index, alias in enumerate(aliases)}
    candidates.sort(key=lambda hit: (order.get(hit.alias, 99), -hit.score, hit.item.y))
    return candidates[0]


def contains_text(screen: Screen, aliases: list[str], threshold: float = BUTTON_SCORE) -> bool:
    return find_button(screen, aliases, threshold) is not None


def _ints(text: str) -> list[int]:
    return [int(value) for value in re.findall(r"\d+", text)]


def find_env_refresh(screen: Screen) -> RefreshInfo | None:
    """投资环境页底部的“剩余次数: N”刷新信息。"""
    for item in screen.items:
        if item.cy / screen.height < 0.55:
            continue
        if match_score(item.text, "剩余次数") < BUTTON_SCORE:
            continue
        numbers = _ints(item.text)
        count = numbers[-1] if numbers else None
        if count is None:
            # OCR 可能把数字拆成相邻文字框。
            for other in screen.items:
                if other is item:
                    continue
                if abs(other.cy - item.cy) < max(30, item.h * 2) and 0 <= other.x - item.right < 180:
                    near = _ints(other.text)
                    if near:
                        count = near[0]
                        break
        return RefreshInfo(item=item, count=count, text=item.text)
    return None


def find_strategy_refreshes(screen: Screen) -> list[RefreshInfo]:
    """投资策略页每张卡下方的“刷新次数 N”。"""
    result: list[RefreshInfo] = []
    for item in screen.items:
        if item.cy / screen.height < 0.55:
            continue
        if match_score(item.text, "刷新次数") < BUTTON_SCORE:
            continue
        numbers = _ints(item.text)
        count = numbers[-1] if numbers else None
        if count is None:
            for other in screen.items:
                if other is item:
                    continue
                if abs(other.cy - item.cy) < max(30, item.h * 2) and 0 <= other.x - item.right < 150:
                    near = _ints(other.text)
                    if near:
                        count = near[0]
                        break
        result.append(RefreshInfo(item=item, count=count, text=item.text))
    result.sort(key=lambda info: info.item.x)
    return result


def refresh_total(infos: list[RefreshInfo]) -> int:
    total = 0
    for info in infos:
        if info.count is None:
            # 已出现“刷新次数”文字但数字识别失败：保守视为还有一次。
            total += 1
        else:
            total += max(0, info.count)
    return total


def card_column(info: RefreshInfo, screen: Screen) -> int:
    return column_for_x(screen, info.item.cx)


def _affix_word_score(text: str, word: str) -> float:
    """词缀匹配：普通子串匹配，但基础词不能吃掉“侵蚀·xxx”变体。"""
    nt, nw = normalize(text), normalize(word)
    if not nt or not nw:
        return 0.0
    if nw in nt and not nw.startswith("侵蚀"):
        # OCR 可能把“侵蚀·随从强化”读成“侵蚀随从强化”。若“随从强化”这个
        # 基础词只出现在“侵蚀”后面，就视为“侵蚀·随从强化”，不要用基础词命中。
        if nt.count(nw) == 1:
            start = nt.find(nw)
            if start >= 2 and nt[start - 2:start] == "侵蚀":
                return 0.0
    return match_score(text, word)


def find_word_hits(
    screen: Screen,
    words: list[str],
    threshold: float = TARGET_SCORE,
    x0: float = 0.0,
    y0: float = 0.50,
    x1: float = 1.0,
    y1: float = 1.0,
) -> list[WordHit]:
    """在指定区域里查找任意一个目标词，返回每个命中的最佳文字框。

    词缀页面通常在屏幕下半部显示 chip；只扫描下半部可避免卡片/说明文字里的
    同名内容造成误判。两字词在 match_score 里只做精确匹配。
    """
    region_items = [
        item for item in screen.items
        if x0 * screen.width <= item.cx <= x1 * screen.width
        and y0 * screen.height <= item.cy <= y1 * screen.height
    ]
    hits: list[WordHit] = []
    for word in words:
        if not normalize(word):
            continue
        best: WordHit | None = None
        for item in region_items:
            score = _affix_word_score(item.text, word)
            if score >= threshold and (best is None or score > best.score):
                best = WordHit(word=word, item=item, score=score)
        if best is not None:
            hits.append(best)
    # 按 x 从左到右排列，方便日志清晰展示。
    hits.sort(key=lambda hit: (hit.item.x, hit.word))
    return hits
