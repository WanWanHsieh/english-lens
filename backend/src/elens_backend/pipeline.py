"""整頁辨識流程：讀圖 → 切行 → 逐行辨識 → 接回段落。"""

from __future__ import annotations

import io
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal, NamedTuple

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from elens_backend.detect import TextMasker
from elens_backend.paragraph import build_paragraphs, group_paragraphs, split_list_items
from elens_backend.segment import LineBox, segment

MAX_PIXELS = 40_000_000  # 約 4000 萬像素，一般手機照片綽綽有餘


ALLOWED_FORMATS = ("JPEG", "PNG", "WEBP")  # 限定格式：EPS 之類會呼叫外部程式的格式一律不讀
_TOO_LARGE = "圖片太大，請縮小到 4000 萬像素以內"


class InvalidImageError(ValueError):
    """上傳的不是可讀的圖片。"""


class ImageTooLargeError(InvalidImageError):
    """圖片像素超過上限。"""


class InvalidRegionError(ValueError):
    """框選的範圍不在圖片裡，或總面積太大。"""


MAX_REGION_AREA_RATIO = 2.0  # 所有框加起來最多是整頁面積的幾倍：避免一堆整頁框讓工作量暴增


LineEngine = Literal["crnn", "tesseract"]


class TaggedText(NamedTuple):
    """一行的辨識結果，附上實際用了哪個引擎（「自動」引擎逐行挑選時用）。"""

    text: str
    engine: LineEngine


# 一次辨識一批文字行；可以只回傳文字，或回傳附引擎名稱的 TaggedText
LineRecognizer = Callable[[Sequence[Image.Image]], Sequence[str | TaggedText]]


@dataclass(frozen=True)
class RecognizedLine:
    box: LineBox
    text: str
    paragraph: int
    engine: LineEngine | None = None  # None：辨識器沒有逐行標示，就是請求指定的引擎


@dataclass(frozen=True)
class PageResult:
    width: int
    height: int
    lines: list[RecognizedLine]
    paragraphs: list[str]
    skipped: int = 0  # 看起來不是英文、沒放進結果的行數

    @property
    def text(self) -> str:
        return "\n\n".join(self.paragraphs)


def load_page(data: bytes, mode: Literal["L", "RGB"] = "L") -> Image.Image:
    """讀取上傳的圖片：依 EXIF 轉正、轉成 `mode`（預設灰階）。

    先看尺寸再解碼，避免超大圖片吃光記憶體。
    """
    try:
        with Image.open(io.BytesIO(data), formats=ALLOWED_FORMATS) as opened:
            if opened.width * opened.height > MAX_PIXELS:
                raise ImageTooLargeError(_TOO_LARGE)
            return ImageOps.exif_transpose(opened).convert(mode)
    except Image.DecompressionBombError as error:  # Pillow 自己的上限（約 1.8 億像素）
        raise ImageTooLargeError(_TOO_LARGE) from error
    except (UnidentifiedImageError, OSError, ValueError) as error:
        if isinstance(error, InvalidImageError):
            raise
        raise InvalidImageError("無法讀取圖片，請上傳 JPG、PNG 或 WebP") from error


def _clip(region: LineBox, width: int, height: int) -> LineBox | None:
    left, top = max(0, region.left), max(0, region.top)
    right, bottom = min(width, region.right), min(height, region.bottom)
    if right - left < 2 or bottom - top < 2:
        return None
    return LineBox(left, top, right - left, bottom - top)


def recognize_page(
    page: Image.Image,
    recognize: LineRecognizer,
    *,
    regions: Sequence[LineBox] = (),
    all_columns: bool = False,
    masker: TextMasker | None = None,
    line_breaks: bool = False,
    keep: Callable[[str], bool] | None = None,
) -> PageResult:
    """辨識整頁或指定的框。

    有框時依框的順序逐框切行，每個框各自分段、框內保留所有欄；沒框就切整頁，
    `all_columns` 決定只留主欄還是所有欄。座標一律換回整張圖的座標。
    `line_breaks`：依原書斷行，每一行自成一段（不依行距分段，行尾連字號也不接回）。
    `masker`：文字偵測模型；給了就先找出文字範圍，範圍外的筆畫不參與切行（框內各自偵測）。
    `keep`：判斷一行辨識結果要不要留下（例如濾掉圖示、中文被辨識成的亂碼）。
    """
    gray = page.convert("L")
    if regions:
        areas = [a for r in regions if (a := _clip(r, gray.width, gray.height))]
        if not areas:
            raise InvalidRegionError("框選的範圍不在圖片裡，請重新框選")
        total = sum(a.width * a.height for a in areas)
        if total > MAX_REGION_AREA_RATIO * gray.width * gray.height:
            raise InvalidRegionError("框重疊太多，請減少或縮小框")
        main_only = False
    else:
        areas = [LineBox(0, 0, gray.width, gray.height)]
        main_only = not all_columns

    boxes: list[LineBox] = []
    crops: list[Image.Image] = []
    groups: list[int] = []
    next_group = 0
    for area in areas:
        sub = gray.crop((area.left, area.top, area.right, area.bottom))
        pixels = np.asarray(sub, dtype=np.uint8)
        mask = masker(pixels) if masker else None
        found = segment(pixels, main_column_only=main_only, text_mask=mask)
        # 每一欄各自分段；段號接續前面的框與欄，所以不同欄、不同框不會併成同一段
        group_of = [0] * len(found.boxes)
        for column in sorted({found.column_of(i) for i in range(len(found.boxes))}):
            members = [i for i in range(len(found.boxes)) if found.column_of(i) == column]
            if line_breaks:  # 依原書斷行：每一行自成一段（對話、童書、詩）
                labels = list(range(len(members)))
            else:
                labels = group_paragraphs([found.boxes[i] for i in members])
            for i, label in zip(members, labels, strict=True):
                group_of[i] = next_group + label
            next_group += max(labels) + 1
        groups.extend(group_of)
        for i, box in enumerate(found.boxes):
            crops.append(found.crop(sub, i))
            boxes.append(LineBox(box.left + area.left, box.top + area.top, box.width, box.height))

    outputs = recognize(crops) if crops else []
    texts = [out if isinstance(out, str) else out.text for out in outputs]
    engines = [None if isinstance(out, str) else out.engine for out in outputs]
    skipped = 0
    if keep is not None:
        # 接在行尾連字號後面、小寫開頭的行（例如只剩「tion.」）是斷字的後半，留下才接得回
        kept = [
            i
            for i, text in enumerate(texts)
            if keep(text)
            or (i > 0 and texts[i - 1].rstrip().endswith("-") and text.lstrip()[:1].islower())
        ]
        skipped = len(texts) - len(kept)
        boxes = [boxes[i] for i in kept]
        texts = [texts[i] for i in kept]
        engines = [engines[i] for i in kept]
        groups = [groups[i] for i in kept]
    if not line_breaks:  # 依原書斷行時本來就每行一段
        groups = split_list_items(boxes, texts, groups)
    paragraphs, labels = build_paragraphs(texts, groups)
    lines = [
        RecognizedLine(box, text, label, engine)
        for box, text, label, engine in zip(boxes, texts, labels, engines, strict=True)
    ]
    return PageResult(gray.width, gray.height, lines, paragraphs, skipped)
