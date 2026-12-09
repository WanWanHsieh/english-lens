"""把逐行辨識的文字接回段落：行距變大的地方分段，行尾連字號接回同一個字。"""

from __future__ import annotations

from collections.abc import Sequence
from itertools import pairwise
from statistics import median

from elens_backend.segment import LineBox

_PARAGRAPH_GAP_RATIO = 1.6  # 行距超過一般行距這麼多倍就當作新段落
_WRAP_GAP_RATIO = 1.8  # 行距超過「最小行距」這麼多倍也分段（對話頁：句與句之間空很開）
_BLANK_LINE_RATIO = 1.2  # 空白超過 1.2 行高就分段（實拍內文都在 0.6 以下，對話頁 1.24 以上）
_MIN_GAP_FLOOR = 0.3  # 最小行距至少算行高的這個比例，避免框重疊（行距 0）時什麼都分段
_SHORT_LINE_RATIO = 1.0  # 行尾離段落右緣超過「行高 × 這個值」才算沒寫滿
_CONTINUES = ("-", "—", "/", ",", ";", "&")  # 這些結尾表示句子明顯還沒完，不斷段
_ENDS_SENTENCE = (".", "!", "?", ":", '"', "'", ")")
_FEW_LINES = 3  # 行數這麼少時，中位數會落在要判斷的那行上，改用最右緣
_MOSTLY_CAPITALS = 0.7  # 一段的字母七成以上是大寫：大寫字的頁面，每行都大寫開頭，不拆


def join_hyphenated(previous: str, following: str) -> str:
    """接起兩行文字。

    前一行以「字母-」結尾、下一行以小寫字母開頭時，視為一個字被斷行（man- + agement），
    把連字號拿掉直接接上；否則中間補一個空格。
    真正的複合字剛好在連字號處斷行（well- + known）會被接成 wellknown，這是已知的取捨。
    """
    if not previous:
        return following
    if not following:
        return previous
    if (
        len(previous) >= 2
        and previous.endswith("-")
        and previous[-2].isalpha()
        and following[0].islower()
    ):
        return previous[:-1] + following
    return f"{previous} {following}"


def group_paragraphs(boxes: Sequence[LineBox]) -> list[int]:
    """依行與行之間的空白，回傳每一行屬於第幾段（從 0 開始）。"""
    if not boxes:
        return []
    gaps = [max(0, cur.top - prev.bottom) for prev, cur in pairwise(boxes)]
    heights = [box.height for box in boxes]
    # 一般行距：取由小到大第 25% 的行距（段落少時中位數會被段落間距拉高）；
    # 至少用行高的一部分當底，避免行距很小時任何差異都分段
    lower_quartile = sorted(gaps)[len(gaps) // 4] if gaps else 0
    floor = median(heights) * _MIN_GAP_FLOOR
    typical_gap = max(lower_quartile, floor)
    # 對話、課本例句：每句之間空很開，只有一句太長換行時才靠得近（Yes it is. It's the best one /
    # these days!）。最小的行距就是「同一句換行」的距離，明顯比它大的都是句與句之間，分段。
    # 行距 0 是框重疊（雜訊、標點），不是換行，不拿來當基準
    positive = [gap for gap in gaps if gap > 0]
    wrap_gap = max(min(positive), floor) if positive else floor
    blank_line = median(heights) * _BLANK_LINE_RATIO
    paragraph = 0
    labels = [0]
    for gap in gaps:
        if (
            gap > typical_gap * _PARAGRAPH_GAP_RATIO
            or gap > wrap_gap * _WRAP_GAP_RATIO
            or gap > blank_line
        ):
            paragraph += 1
        labels.append(paragraph)
    return labels


def split_list_items(
    boxes: Sequence[LineBox], texts: Sequence[str], labels: Sequence[int]
) -> list[int]:
    """同一段裡，前一行沒寫滿、也沒有句尾標點，下一行又大寫開頭時，拆成新段落。

    對付清單、表格、標題這類行距和內文一樣、但每行各自獨立的文字（`A row in height order` /
    `A person wearing a red tie`）。
    - 段落右緣用各行右緣的中位數（三行以內取最大值）：寫滿整欄的標題不會讓內文每行都像沒寫滿。
    - 大寫字為主的段落不拆（每行都大寫開頭）。
    - 前一行以句號等結尾也不拆，避免參差不齊的內文被切成一句一段。
    已知取捨：前一行明顯比其他行短、下一行以人名或 I 開頭時，可能被誤拆。
    """
    if len(boxes) < 2:
        return list(labels)
    members: dict[int, list[int]] = {}
    for index, label in enumerate(labels):
        members.setdefault(label, []).append(index)

    # 每段各自往下拆，段號用 (原段號, 第幾小段) 排序後重新編號（不同欄的行可能交錯排列）
    part_of: dict[int, tuple[int, int]] = {}
    for label, indexes in members.items():
        rights = [boxes[i].right for i in indexes]
        unit = median(boxes[i].height for i in indexes)  # 每段各自的行高：大字標題框不影響內文
        right_edge = max(rights) if len(rights) <= _FEW_LINES else median(rights)
        letters = [c for i in indexes for c in texts[i] if c.isalpha()]
        capitals = sum(c.isupper() for c in letters) / len(letters) if letters else 1.0
        part = 0
        for position, i in enumerate(indexes):
            part_of[i] = (label, part)
            if position + 1 == len(indexes) or capitals >= _MOSTLY_CAPITALS:
                continue
            previous, following = texts[i].strip(), texts[indexes[position + 1]].strip()
            if not previous or not following:
                continue
            short = right_edge - boxes[i].right > unit * _SHORT_LINE_RATIO
            open_ended = not previous.endswith(_CONTINUES + _ENDS_SENTENCE)
            capital = following[0].isupper()
            if short and open_ended and capital:
                part += 1
    order = {key: n for n, key in enumerate(sorted(set(part_of.values())))}
    return [order[part_of[i]] for i in range(len(labels))]


def build_paragraphs(texts: Sequence[str], labels: Sequence[int]) -> tuple[list[str], list[int]]:
    """把同一段的行依序接起來。

    整段都辨識不出文字的段落會略過，所以回傳的段號會重新編號，和段落清單的索引一致；
    屬於被略過段落的行，段號是 -1。
    """
    joined: dict[int, str] = {}
    for text, label in zip(texts, labels, strict=True):
        cleaned = " ".join(text.split())
        if cleaned:
            joined[label] = join_hyphenated(joined.get(label, ""), cleaned)
    renumber = {label: index for index, label in enumerate(sorted(joined))}
    return [joined[label] for label in sorted(joined)], [
        renumber.get(label, -1) for label in labels
    ]
