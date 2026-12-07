"""整頁辨識流程：讀圖 → 切行 → 逐行辨識 → 接回段落。"""

from __future__ import annotations

import io
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from elens_backend.paragraph import build_paragraphs, group_paragraphs
from elens_backend.segment import LineBox, segment
from elens_ml.evaluate import ImageRecognizer

MAX_PIXELS = 40_000_000  # 約 4000 萬像素，一般手機照片綽綽有餘


ALLOWED_FORMATS = ("JPEG", "PNG", "WEBP")  # 限定格式：EPS 之類會呼叫外部程式的格式一律不讀
_TOO_LARGE = "圖片太大，請縮小到 4000 萬像素以內"


class InvalidImageError(ValueError):
    """上傳的不是可讀的圖片。"""


class ImageTooLargeError(InvalidImageError):
    """圖片像素超過上限。"""


@dataclass(frozen=True)
class RecognizedLine:
    box: LineBox
    text: str
    paragraph: int


@dataclass(frozen=True)
class PageResult:
    width: int
    height: int
    lines: list[RecognizedLine]
    paragraphs: list[str]

    @property
    def text(self) -> str:
        return "\n\n".join(self.paragraphs)


def load_page(data: bytes) -> Image.Image:
    """讀取上傳的圖片：依 EXIF 轉正、轉灰階。先看尺寸再解碼，避免超大圖片吃光記憶體。"""
    try:
        with Image.open(io.BytesIO(data), formats=ALLOWED_FORMATS) as opened:
            if opened.width * opened.height > MAX_PIXELS:
                raise ImageTooLargeError(_TOO_LARGE)
            return ImageOps.exif_transpose(opened).convert("L")
    except Image.DecompressionBombError as error:  # Pillow 自己的上限（約 1.8 億像素）
        raise ImageTooLargeError(_TOO_LARGE) from error
    except (UnidentifiedImageError, OSError, ValueError) as error:
        if isinstance(error, InvalidImageError):
            raise
        raise InvalidImageError("無法讀取圖片，請上傳 JPG、PNG 或 WebP") from error


def recognize_page(page: Image.Image, recognize: ImageRecognizer) -> PageResult:
    gray = page.convert("L")
    lines_found = segment(np.asarray(gray, dtype=np.uint8))
    boxes = lines_found.boxes
    texts = recognize([lines_found.crop(gray, i) for i in range(len(boxes))]) if boxes else []
    paragraphs, labels = build_paragraphs(texts, group_paragraphs(boxes))
    lines = [
        RecognizedLine(box, text, label)
        for box, text, label in zip(boxes, texts, labels, strict=True)
    ]
    return PageResult(gray.width, gray.height, lines, paragraphs)
