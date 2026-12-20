# -*- coding: utf-8 -*-
"""RapidOCR 封装：输入 PIL 图片，返回带完整客户区坐标的文字框。"""
from __future__ import annotations

import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
VENDOR = ROOT / "vendor"
# 离线依赖放在项目 vendor 目录；若用户用 requirements.txt 安装则可直接从环境导入。
if VENDOR.is_dir() and str(VENDOR) not in sys.path:
    sys.path.insert(0, str(VENDOR))

from .config import OCR_MIN_CONFIDENCE  # noqa: E402


@dataclass
class OcrItem:
    text: str
    confidence: float
    x: float
    y: float
    w: float
    h: float

    @property
    def cx(self) -> float:
        return self.x + self.w / 2.0

    @property
    def cy(self) -> float:
        return self.y + self.h / 2.0

    @property
    def right(self) -> float:
        return self.x + self.w

    @property
    def bottom(self) -> float:
        return self.y + self.h


@dataclass
class Screen:
    image: Image.Image
    items: list[OcrItem] = field(default_factory=list)
    width: int = 1
    height: int = 1

    @property
    def raw_text(self) -> str:
        return "\n".join(item.text for item in self.items)

    def items_in(
        self,
        x0: float = 0.0,
        y0: float = 0.0,
        x1: float = 1.0,
        y1: float = 1.0,
    ) -> list[OcrItem]:
        left, top, right, bottom = x0 * self.width, y0 * self.height, x1 * self.width, y1 * self.height
        return [
            item for item in self.items
            if left <= item.cx <= right and top <= item.cy <= bottom
        ]


_engine = None
_engine_lock = threading.Lock()
_recognize_lock = threading.Lock()


def get_engine():
    global _engine
    if _engine is None:
        with _engine_lock:
            if _engine is None:
                from rapidocr_onnxruntime import RapidOCR

                _engine = RapidOCR()
    return _engine


def recognize(image: Image.Image, region: Optional[tuple[float, float, float, float]] = None) -> Screen:
    """对整张图或相对区域 (x0,y0,x1,y1) 做 OCR。

    返回的 Screen.image 始终是完整客户区图片，OcrItem 坐标也是完整客户区坐标。
    """
    if image.mode != "RGB":
        image = image.convert("RGB")
    full_width, full_height = image.size
    x0 = y0 = 0
    crop = image
    if region is not None:
        left = max(0, min(full_width - 1, int(round(region[0] * full_width))))
        top = max(0, min(full_height - 1, int(round(region[1] * full_height))))
        right = max(left + 1, min(full_width, int(round(region[2] * full_width))))
        bottom = max(top + 1, min(full_height, int(round(region[3] * full_height))))
        crop = image.crop((left, top, right, bottom))
        x0, y0 = left, top

    import numpy as np

    array = np.asarray(crop)
    # RapidOCR 的 ndarray 输入沿用 OpenCV 的 BGR 顺序。
    bgr = array[:, :, ::-1].copy()
    engine = get_engine()
    with _recognize_lock:
        output = engine(bgr)
    if isinstance(output, tuple):
        result = output[0]
    else:
        result = output

    items: list[OcrItem] = []
    for row in result or []:
        try:
            points, text, confidence = row[0], str(row[1]), float(row[2])
        except Exception:
            continue
        text = text.strip()
        if not text or confidence < OCR_MIN_CONFIDENCE:
            continue
        xs = [float(point[0]) for point in points]
        ys = [float(point[1]) for point in points]
        left, top = min(xs) + x0, min(ys) + y0
        width = max(0.0, max(xs) - min(xs))
        height = max(0.0, max(ys) - min(ys))
        items.append(OcrItem(text, confidence, left, top, width, height))

    # 从上到下、从左到右，便于日志阅读。
    items.sort(key=lambda item: (round(item.cy / 12), item.x))
    return Screen(image=image, items=items, width=full_width, height=full_height)


def warm_up() -> None:
    """在主线程之外初始化 OCR，避免第一次点击时等待过久。"""
    get_engine()
