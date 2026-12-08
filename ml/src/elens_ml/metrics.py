"""CTC 解碼與文字辨識的評估指標（CER、WER）。"""

from __future__ import annotations

from collections.abc import Hashable, Sequence

import numpy as np
import numpy.typing as npt

from elens_ml.charset import BLANK_INDEX, decode


def greedy_decode(logits: npt.NDArray[np.floating]) -> list[str]:
    """CTC 貪婪解碼：每個時間點取機率最高的類別 → 合併連續重複 → 去掉 blank。

    `logits` 形狀為 (batch, time, classes)。
    例：`h h blank e l l blank l o` → `hello`（中間的 blank 讓兩個 l 不被合併）。
    """
    best = np.argmax(logits, axis=-1)
    texts: list[str] = []
    for path in best:
        collapsed = [int(index) for i, index in enumerate(path) if i == 0 or index != path[i - 1]]
        texts.append(decode([index for index in collapsed if index != BLANK_INDEX]))
    return texts


def line_confidence(logits: npt.NDArray[np.floating]) -> float:
    """一行的信心分數（0～1）：非 blank 的時間點上，最高類別機率的平均。

    `logits` 形狀為 (time, classes)。整行都是 blank（沒認出字）時回傳 0。
    """
    shifted = logits.astype(np.float64) - logits.max(axis=-1, keepdims=True)
    probs = np.exp(shifted) / np.exp(shifted).sum(axis=-1, keepdims=True)
    best = probs.argmax(axis=-1)
    kept = probs.max(axis=-1)[best != BLANK_INDEX]
    return float(kept.mean()) if kept.size else 0.0


def edit_distance(reference: Sequence[Hashable], hypothesis: Sequence[Hashable]) -> int:
    """Levenshtein 距離：把 hypothesis 改成 reference 最少要幾次插入、刪除、替換。"""
    previous = list(range(len(hypothesis) + 1))
    for i, ref_item in enumerate(reference, start=1):
        current = [i]
        for j, hyp_item in enumerate(hypothesis, start=1):
            cost = 0 if ref_item == hyp_item else 1
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + cost))
        previous = current
    return previous[-1]


def character_error_rate(references: Sequence[str], hypotheses: Sequence[str]) -> float:
    """CER：所有樣本的字元編輯距離總和 ÷ 正確答案的字元總數。"""
    return _error_rate([list(r) for r in references], [list(h) for h in hypotheses])


def word_error_rate(references: Sequence[str], hypotheses: Sequence[str]) -> float:
    """WER：以空白切成單字後計算，算法同 CER。"""
    return _error_rate([r.split() for r in references], [h.split() for h in hypotheses])


def _error_rate(references: Sequence[Sequence[str]], hypotheses: Sequence[Sequence[str]]) -> float:
    if len(references) != len(hypotheses):
        raise ValueError("references 和 hypotheses 數量不同")
    total = sum(len(reference) for reference in references)
    if total == 0:
        raise ValueError("正確答案是空的，無法計算錯誤率")
    errors = sum(edit_distance(r, h) for r, h in zip(references, hypotheses, strict=True))
    return errors / total
