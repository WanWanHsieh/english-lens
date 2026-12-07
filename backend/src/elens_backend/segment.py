"""把整頁照片切成一行一行。

做法：自適應二值化 → 找出每個連通的筆畫（連通元件）→ 依字高把「正常大小的字」水平膨脹，
同一行的字會黏成一條 → 每一條就是一行；i 的點、標點這類小筆畫再分配給最近的行。
比整頁水平投影更能容忍輕微傾斜、書頁彎曲和雜點。切圖時把不屬於這行的筆畫塗白，
避免傾斜時上下行的字母混進來。

預設只留主欄；`main_column_only=False` 時保留所有欄，並依欄由左到右排序。
表格、手寫會切錯（已知限制，寫在 README）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import cv2
import numpy as np
import numpy.typing as npt
from PIL import Image

_MAX_COMPONENTS = 60_000  # 正常整頁文字約數千個筆畫；太多時拒絕，避免算很久
_MAX_BLOBS = 5_000
_MIN_LINE_SIZE = 8  # 行高或行寬小於這個像素數的多半是雜點
_SPECK_AREA_RATIO = 0.015  # 面積小於 (字高² x 這個比例) 的是雜點
_SMALL_HEIGHT_RATIO = 0.4  # 比字高的這個比例還矮：點、逗號等小筆畫
_TALL_HEIGHT_RATIO = 2.0  # 比字高的這個倍數還高：上下行黏在一起的字，或圖形
_MAX_TALL_RATIO = 4.0  # 再更高的視為圖形，丟掉
_SAME_LINE_OVERLAP = 0.5  # 兩段的垂直重疊超過矮者高度的這個比例，就算同一行
_MAX_WORD_GAP_RATIO = 2.0  # 同一行兩段之間最多空幾個字高；再遠視為另一欄
_KERNEL_RATIO = 0.8  # 水平膨脹的寬度（字高的倍數）：補滿字距、詞距，但不跨過欄間距
_COLUMN_ALIGN_RATIO = 2.0  # 左緣相差在幾個字高以內，算同一欄
_INSIDE_COLUMN_RATIO = 0.8  # 一行有這個比例的寬度落在主欄範圍內，也算主欄（置中標題、縮排）
_DETECTED_VERTICAL_MARGIN = 6.0  # 有文字偵測時，主欄上下多容許幾個字高（標題常離內文較遠）
_DARK_BACKGROUND_RATIO = 0.6  # 文字區塊裡超過這個比例是深色：深色底淺色字
_MIN_POLARITY_PIXELS = 64  # 區塊少於這個像素數就不判斷深淺


class PageTooComplexError(ValueError):
    """筆畫或文字區塊多到不像一頁文字（例如雜訊圖、刻意構造的圖片）。"""


@dataclass(frozen=True)
class LineBox:
    left: int
    top: int
    width: int
    height: int

    @property
    def right(self) -> int:
        return self.left + self.width

    @property
    def bottom(self) -> int:
        return self.top + self.height


@dataclass(frozen=True)
class Segmentation:
    """切行結果。

    `labels`：每個像素屬於哪個連通元件；`owner`：每個元件屬於第幾行（-1 = 不屬於任何行）。
    """

    boxes: list[LineBox]
    labels: npt.NDArray[np.int32] = field(repr=False)
    owner: npt.NDArray[np.int32] = field(repr=False)
    columns: list[int] = field(default_factory=list)
    """每一行屬於第幾欄（由左到右）；只留主欄時全是 0。"""
    ignored: npt.NDArray[np.bool_] | None = field(default=None, repr=False)
    """文字遮罩外的筆畫像素（切圖時塗白）；沒有遮罩時是 None。"""
    flipped: npt.NDArray[np.bool_] | None = field(default=None, repr=False)
    """深色底淺色字、切行前反白過的像素（切圖時也要反白）；沒有時是 None。"""

    def column_of(self, index: int) -> int:
        return self.columns[index] if self.columns else 0

    def crop(self, page: Image.Image, index: int, pad_ratio: float = 0.2) -> Image.Image:
        """切出第 index 行，四周多留一點邊；不屬於這一行的筆畫塗成白色。"""
        box = self.boxes[index]
        pad = max(2, round(box.height * pad_ratio))
        left, top = max(0, box.left - pad), max(0, box.top - pad)
        right, bottom = min(page.width, box.right + pad), min(page.height, box.bottom + pad)
        pixels = np.array(page.convert("L").crop((left, top, right, bottom)), dtype=np.uint8)
        if self.flipped is not None:  # 黑底白字：和切行時一樣反白，辨識模型只看過深色字
            flip = self.flipped[top:bottom, left:right]
            pixels[flip] = 255 - pixels[flip]
        region = self.labels[top:bottom, left:right]
        others = (region != 0) & (self.owner[region] != index)
        if self.ignored is not None:
            others |= self.ignored[top:bottom, left:right]  # 插圖、橫線等遮罩外的筆畫
        pixels[others] = 255
        return Image.fromarray(pixels, mode="L")


def binarize(gray: npt.NDArray[np.uint8]) -> npt.NDArray[np.uint8]:
    """字變成 1、背景變成 0。用自適應門檻，照片光線不均時也能分出字。"""
    block = max(15, (min(gray.shape) // 40) | 1)  # 必須是奇數
    blurred = cv2.GaussianBlur(gray, (3, 3), 0)
    binary = cv2.adaptiveThreshold(
        blurred, 1, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, block, 15
    )
    return np.asarray(binary, dtype=np.uint8)


def light_text_regions(
    gray: npt.NDArray[np.uint8], text_mask: npt.NDArray[np.bool_]
) -> npt.NDArray[np.bool_]:
    """找出文字遮罩裡「深色底、淺色字」的區塊，回傳要反白的像素。

    每塊連在一起的遮罩各自用 Otsu 分成深淺兩群：一般深色字的區塊，字只佔一小部分（偵測框
    會往外擴）；大部分像素是深色時，就是黑底白字。
    """
    flipped = np.zeros(gray.shape, dtype=bool)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(
        text_mask.astype(np.uint8), connectivity=8
    )
    for i in range(1, count):
        x, y, w, h = (int(v) for v in stats[i, :4])
        inside = labels[y : y + h, x : x + w] == i
        pixels = gray[y : y + h, x : x + w][inside]
        if pixels.size < _MIN_POLARITY_PIXELS or int(pixels.max()) - int(pixels.min()) < 32:
            continue  # 太小或幾乎沒有對比：看不出深淺，維持原樣
        threshold, _ = cv2.threshold(
            pixels.reshape(1, -1), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
        )
        if np.mean(pixels <= threshold) > _DARK_BACKGROUND_RATIO:
            flipped[y : y + h, x : x + w] |= inside
    return flipped


def _empty(shape: tuple[int, ...]) -> Segmentation:
    return Segmentation([], np.zeros(shape, dtype=np.int32), np.full(1, -1, dtype=np.int32))


def main_column(
    boxes: list[LineBox], char_height: float, vertical_margin: float = 2.0
) -> list[int]:
    """找出文字面積最大的一欄，回傳屬於它的行的索引。

    先依左緣分群（左對齊的內文左緣幾乎相同），取總面積最大的群當主欄；
    其他行只要大部分寬度落在主欄的左右範圍內（置中的標題、縮排的行）也算進來。
    `vertical_margin`：主欄上下多容許幾個字高（有文字偵測時雜訊少，可以放寬，收進離內文較遠的標題）。
    """
    if not boxes:
        return []
    groups: list[list[int]] = []
    for index in sorted(range(len(boxes)), key=lambda i: boxes[i].left):
        if groups and boxes[index].left - boxes[groups[-1][-1]].left <= (
            _COLUMN_ALIGN_RATIO * char_height
        ):
            groups[-1].append(index)
        else:
            groups.append([index])
    main = set(max(groups, key=lambda g: sum(boxes[i].width * boxes[i].height for i in g)))
    # 主欄範圍：左緣取最左；右緣取多數行的右緣（標題尾巴的雜字不會把範圍撐寬），
    # 上下只往外多容許幾個字高，避免把照片邊緣背景的雜訊算進來
    left = min(boxes[i].left for i in main)
    right = float(np.percentile([boxes[i].right for i in main], 75)) + char_height
    top = min(boxes[i].top for i in main) - vertical_margin * char_height
    bottom = max(boxes[i].bottom for i in main) + vertical_margin * char_height
    selected = []
    for index, box in enumerate(boxes):
        inside = max(0.0, min(box.right, right) - max(box.left, left))
        within = top <= box.top and box.bottom <= bottom
        if index in main or (within and inside >= _INSIDE_COLUMN_RATIO * box.width):
            selected.append(index)
    return selected


def split_columns(boxes: list[LineBox]) -> list[list[int]]:
    """依水平範圍分欄：左右範圍有重疊的行連成同一欄（攤開的左右兩頁、並排的欄）。

    回傳每一欄的行索引，欄由左到右、欄內由上到下。跨欄的大標題會把兩欄連成一欄，
    這時退回單純由上到下的順序。
    """
    parent = list(range(len(boxes)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    by_left = sorted(range(len(boxes)), key=lambda i: boxes[i].left)
    reach = -1  # 目前這一串重疊行的最右緣
    previous = -1
    for index in by_left:
        if previous >= 0 and boxes[index].left < reach:
            parent[root(index)] = root(previous)
        reach = max(reach, boxes[index].right) if previous >= 0 else boxes[index].right
        previous = index
    groups: dict[int, list[int]] = {}
    for index in range(len(boxes)):
        groups.setdefault(root(index), []).append(index)
    columns = sorted(groups.values(), key=lambda g: min(boxes[i].left for i in g))
    return [sorted(g, key=lambda i: boxes[i].top) for g in columns]


def segment(
    gray: npt.NDArray[np.uint8],
    *,
    main_column_only: bool = True,
    text_mask: npt.NDArray[np.bool_] | None = None,
) -> Segmentation:
    """回傳由上到下的每一行，以及切圖需要的元件資訊。

    `text_mask`：文字偵測模型找到的文字範圍（同大小）。給了就只看範圍內的筆畫，
    插圖、色塊邊緣、橫線、背面透字不會混進來；None 時用全部筆畫（規則式切行）。
    """
    flipped = None
    if text_mask is not None:
        flipped = light_text_regions(gray, text_mask)
        if flipped.any():  # 深色底的淺色字（黑底白字的標題）先反白，後面一律當成深色字處理
            gray = np.where(flipped, 255 - gray, gray).astype(np.uint8)
        else:
            flipped = None
    binary = binarize(gray)
    ignored = None
    if text_mask is not None:
        ignored = (binary != 0) & ~text_mask
        binary &= text_mask.astype(np.uint8)  # 遮罩外的筆畫一律清掉
    count, labels, stats, _ = cv2.connectedComponentsWithStats(binary, connectivity=8)
    if count <= 1:
        return _empty(binary.shape)
    if count > _MAX_COMPONENTS:
        raise PageTooComplexError("圖片內容太複雜（筆畫太多），請只拍要辨識的文字")
    lefts = stats[:, cv2.CC_STAT_LEFT]
    tops = stats[:, cv2.CC_STAT_TOP]
    widths = stats[:, cv2.CC_STAT_WIDTH]
    heights = stats[:, cv2.CC_STAT_HEIGHT]
    areas = stats[:, cv2.CC_STAT_AREA]

    # 字高：取「不是極小雜點」的元件高度中位數
    candidates = np.flatnonzero((areas >= 4) & (heights >= 4))
    candidates = candidates[candidates != 0]
    if candidates.size == 0:
        return _empty(binary.shape)
    char_height = float(np.median(heights[candidates]))

    ids = np.arange(count)
    real = (ids != 0) & (areas >= max(4.0, _SPECK_AREA_RATIO * char_height**2))
    core = real & (heights >= _SMALL_HEIGHT_RATIO * char_height)
    core &= heights <= _TALL_HEIGHT_RATIO * char_height
    small = real & (heights < _SMALL_HEIGHT_RATIO * char_height)
    small &= widths <= 2 * char_height  # 長橫線（表格線、底線）不分配
    tall = real & ~core & ~small & (heights <= _MAX_TALL_RATIO * char_height)
    if not core.any():
        return _empty(binary.shape)

    # 正常大小的字水平膨脹：字距、詞距會被填滿，行距不受影響
    core_mask = core[labels].astype(np.uint8)
    kernel_width = max(3, round(char_height * _KERNEL_RATIO) | 1)
    smeared = cv2.dilate(core_mask, np.ones((1, kernel_width), np.uint8))
    blob_count, blob_labels = cv2.connectedComponents(smeared, connectivity=8)

    # 每個正常字屬於哪一條：膨脹後的圖包含原本的筆畫，所以一個字的所有像素一定在同一條裡
    inside = core_mask.astype(bool)
    blob_of = np.full(count, -1, dtype=np.int64)
    blob_of[labels[inside]] = blob_labels[inside]

    core_ids = np.flatnonzero(core)
    core_blobs = blob_of[core_ids]
    rights = lefts + widths
    bottoms = tops + heights
    blob_top = _reduce_by(np.minimum, core_blobs, tops[core_ids], blob_count)
    blob_bottom = _reduce_by(np.maximum, core_blobs, bottoms[core_ids], blob_count)
    blob_left = _reduce_by(np.minimum, core_blobs, lefts[core_ids], blob_count)
    blob_right = _reduce_by(np.maximum, core_blobs, rights[core_ids], blob_count)
    blob_ids = np.unique(core_blobs)
    if blob_ids.size > _MAX_BLOBS:
        raise PageTooComplexError("圖片內容太複雜（筆畫或文字區塊太多），請只拍要辨識的文字")

    # 同一條水平線上、詞距特別大而沒黏起來的條合併成同一行；離太遠的（另一欄）不合併
    line_of_blob = np.full(blob_count, -1, dtype=np.int64)
    line_top, line_bottom, line_left, line_right = (
        np.zeros(blob_ids.size, dtype=np.int64) for _ in range(4)
    )
    n = 0
    for blob in blob_ids[np.lexsort((blob_top[blob_ids], blob_left[blob_ids]))]:
        top, bottom = blob_top[blob], blob_bottom[blob]
        left, right = blob_left[blob], blob_right[blob]
        overlap = np.minimum(bottom, line_bottom[:n]) - np.maximum(top, line_top[:n])
        gap = np.maximum(left, line_left[:n]) - np.minimum(right, line_right[:n])
        shorter = np.minimum(bottom - top, line_bottom[:n] - line_top[:n])
        hits = np.flatnonzero(
            (overlap > _SAME_LINE_OVERLAP * shorter) & (gap <= _MAX_WORD_GAP_RATIO * char_height)
        )
        index = int(hits[0]) if hits.size else n
        if index == n:
            line_top[n], line_bottom[n], line_left[n], line_right[n] = top, bottom, left, right
            n += 1
        else:
            line_top[index] = min(top, line_top[index])
            line_bottom[index] = max(bottom, line_bottom[index])
            line_left[index] = min(left, line_left[index])
            line_right[index] = max(right, line_right[index])
        line_of_blob[blob] = index
    line_top, line_bottom = line_top[:n], line_bottom[:n]
    line_left, line_right = line_left[:n], line_right[:n]

    owner = np.full(count, -1, dtype=np.int64)
    owner[core_ids] = line_of_blob[core_blobs]

    # 小筆畫與太高的字：分配給水平上有重疊（容許一個字高的距離）、垂直距離最近的行。
    # 分批用矩陣一次算完（每批 元件數 x 行數 控制在約 400 萬格）
    extra = np.flatnonzero(small | tall)
    block = max(1, 4_000_000 // max(1, n))
    for start in range(0, extra.size, block):
        ids = extra[start : start + block]
        center = (tops[ids] + heights[ids] / 2)[:, None]
        reachable = ~(
            (line_left[None, :] - char_height > rights[ids][:, None])
            | (line_right[None, :] + char_height < lefts[ids][:, None])
        )
        distance = np.minimum(np.abs(center - line_top), np.abs(center - line_bottom))
        distance[(line_top <= center) & (center <= line_bottom)] = 0.0
        distance[~reachable] = np.inf
        best = distance.argmin(axis=1)
        best_distance = distance[np.arange(ids.size), best]
        owner[ids] = np.where(best_distance < char_height * 0.8, best, -1)

    assigned = np.flatnonzero(owner >= 0)
    lines_of = owner[assigned]
    box_left = _reduce_by(np.minimum, lines_of, lefts[assigned], n)
    box_top = _reduce_by(np.minimum, lines_of, tops[assigned], n)
    box_right = _reduce_by(np.maximum, lines_of, rights[assigned], n)
    box_bottom = _reduce_by(np.maximum, lines_of, bottoms[assigned], n)
    boxes = [
        LineBox(
            int(box_left[i]),
            int(box_top[i]),
            int(box_right[i] - box_left[i]),
            int(box_bottom[i] - box_top[i]),
        )
        for i in range(n)
    ]

    # 先丟掉太小的「行」（雜點），再只留主欄（多益書旁邊的中文註解、攤開的另一頁），依上緣排序
    candidates_idx = [i for i in range(n) if min(boxes[i].width, boxes[i].height) >= _MIN_LINE_SIZE]
    if main_column_only:
        margin = _DETECTED_VERTICAL_MARGIN if text_mask is not None else 2.0
        chosen = main_column([boxes[i] for i in candidates_idx], char_height, margin)
        order = sorted((candidates_idx[i] for i in chosen), key=lambda i: boxes[i].top)
        columns = [0] * len(order)
    else:
        # 所有欄：一欄念完再念下一欄，不是左右兩欄交錯
        groups = split_columns([boxes[i] for i in candidates_idx])
        order = [candidates_idx[i] for group in groups for i in group]
        columns = [number for number, group in enumerate(groups) for _ in group]
    remap = np.full(n + 1, -1, dtype=np.int32)  # 最後一格給 owner = -1 用
    remap[order] = np.arange(len(order), dtype=np.int32)
    return Segmentation(
        boxes=[boxes[i] for i in order],
        labels=labels.astype(np.int32, copy=False),
        owner=remap[owner].astype(np.int32),
        columns=columns,
        ignored=ignored,
        flipped=flipped,
    )


def _reduce_by(
    func: np.ufunc, groups: npt.NDArray[np.int64], values: npt.NDArray[Any], size: int
) -> npt.NDArray[np.int64]:
    """依 groups 分組，對每組的 values 取最小（np.minimum）或最大（np.maximum）。"""
    initial = np.iinfo(np.int64).max if func is np.minimum else np.iinfo(np.int64).min
    result = np.full(size, initial, dtype=np.int64)
    func.at(result, groups, values)
    return result


def find_lines(gray: npt.NDArray[np.uint8]) -> list[LineBox]:
    """只要每一行的外框時使用。"""
    return segment(gray).boxes
