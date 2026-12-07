"""把逐行辨識的文字接回段落：行距變大的地方分段，行尾連字號接回同一個字。"""

from __future__ import annotations

from collections.abc import Sequence
from itertools import pairwise
from statistics import median

from elens_backend.segment import LineBox

_PARAGRAPH_GAP_RATIO = 1.6  # 行距超過一般行距這麼多倍就當作新段落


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
    typical_gap = max(lower_quartile, median(heights) * 0.3)
    paragraph = 0
    labels = [0]
    for gap in gaps:
        if gap > typical_gap * _PARAGRAPH_GAP_RATIO:
            paragraph += 1
        labels.append(paragraph)
    return labels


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
