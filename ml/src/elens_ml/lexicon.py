"""用單字表修正 CRNN 的辨識結果（字典引導的 CTC 重新評分）。

貪婪解碼只看每個時間點最可能的字元，沒有「單字」的概念，所以會出現 `Welook`、`efluent`
這種錯。這裡對每個不在單字表裡的字：

1. 列出候選：拆成兩個字（Welook → We look）、或和它只差一個字母的字（efluent → effluent）。
2. 用 CTC 前向演算法算「這一行圖片念成這段文字」的對數機率，候選換進整行後重新算分。
3. 候選分數加上「是真的單字」的加分 `bonus` 後，比原文高才換掉；人名、專有名詞這類
   模型很有把握的字，原文分數高很多，會保留下來。

只用到模型輸出的機率，不需要重新訓練模型；`bonus` 在 B-MOD 驗證組的一小部分上調整。
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import numpy.typing as npt

from elens_ml.charset import BLANK_INDEX, encode, is_supported

DEFAULT_BONUS = 6.0  # 在 B-MOD medium 前 400 行調出來的（0～8 之間 6 最好）
_MIN_LENGTH = 2  # 一個字母的「字」（a、I、標點旁的雜點）不修
_MAX_LENGTH = 24
_SINGLE_LETTER_WORDS = frozenset({"a", "i"})
# 最差情況的上限：每個候選都要重算一次整行 CTC（約 1 ms），模糊或亂碼的行可能有上百個候選
MAX_EVALUATIONS_PER_LINE = 200
# 字尾的這些常是 ! 認錯。] 不算：模型常把左括號認成 (，看不出 [chars] 是成對的括號；
# 字母後面的 1 也不算：Figure1、page1、腳註上標的 end1 是正常的
_LOOKS_LIKE_BANG = frozenset("lI")
_LOOKS_LIKE_I = frozenset({"[", "l"})  # 單獨一個時常是 I 認錯（| 不在 CRNN 字元集）
_TOKEN = re.compile(r"^([^A-Za-z]*)([A-Za-z][A-Za-z'-]*[A-Za-z]|[A-Za-z])([^A-Za-z]*)$")


def log_softmax(logits: npt.NDArray[np.floating]) -> npt.NDArray[np.float64]:
    shifted = logits.astype(np.float64) - logits.max(axis=-1, keepdims=True)
    result: npt.NDArray[np.float64] = shifted - np.log(np.exp(shifted).sum(axis=-1, keepdims=True))
    return result


def ctc_log_likelihood(log_probs: npt.NDArray[np.float64], text: str) -> float:
    """CTC 前向演算法：所有能收斂成 `text` 的路徑機率總和（取對數）。

    `log_probs` 形狀為 (time, classes)，已做 log_softmax。文字有字元集外的字時回傳 -inf。
    """
    if not is_supported(text):
        return float("-inf")
    if not text:  # 空字串只有「全是 blank」一條路徑
        return float(log_probs[:, BLANK_INDEX].sum())
    labels = encode(text)
    # 擴充序列：blank, c1, blank, c2, ..., blank
    extended = [BLANK_INDEX]
    for label in labels:
        extended += [label, BLANK_INDEX]
    size = len(extended)
    steps = log_probs.shape[0]
    if len(labels) > steps:
        return float("-inf")
    ext = np.array(extended)
    # 可以從 s-2 跳過來的位置：本身不是 blank，且和 s-2 的字元不同（重複字元中間一定要有 blank）
    can_skip = np.zeros(size, dtype=bool)
    can_skip[2:] = (ext[2:] != BLANK_INDEX) & (ext[2:] != ext[:-2])
    alpha = np.full(size, -np.inf)
    alpha[0] = log_probs[0, ext[0]]
    alpha[1] = log_probs[0, ext[1]]
    for t in range(1, steps):
        stay = alpha
        step = np.concatenate(([-np.inf], alpha[:-1]))
        skip = np.where(can_skip, np.concatenate(([-np.inf, -np.inf], alpha[:-2])), -np.inf)
        alpha = np.logaddexp(np.logaddexp(stay, step), skip) + log_probs[t, ext]
    return float(np.logaddexp(alpha[-1], alpha[-2]))


def _deletes(word: str) -> set[str]:
    return {word[:i] + word[i + 1 :] for i in range(len(word))}


@dataclass
class Lexicon:
    """小寫單字集合，加上「刪掉一個字母」的索引，用來快速找編輯距離 1 的候選字。"""

    words: frozenset[str]
    _by_delete: dict[str, set[str]] = field(default_factory=dict, repr=False)

    @classmethod
    def from_words(cls, words: Iterable[str]) -> Lexicon:
        cleaned = frozenset(
            w.lower()
            for w in words
            if w.isascii() and w.isalpha() and _MIN_LENGTH <= len(w) <= _MAX_LENGTH
        )
        lexicon = cls(cleaned | _SINGLE_LETTER_WORDS)
        for word in cleaned:
            for key in _deletes(word):
                lexicon._by_delete.setdefault(key, set()).add(word)
        return lexicon

    def __contains__(self, word: str) -> bool:
        return word.lower() in self.words

    def candidates(self, word: str) -> set[str]:
        """和 `word`（小寫）只差一個字母（多、少、換一個）的單字，以及拆成兩個字的組合。"""
        found: set[str] = set()
        own = _deletes(word)
        for key in own:
            if key in self.words:  # 多一個字母：efflluent → effluent
                found.add(key)
            found |= self._by_delete.get(key, set())  # 換一個字母
        found |= self._by_delete.get(word, set())  # 少一個字母：efluent → effluent
        for i in range(1, len(word)):
            left, right = word[:i], word[i:]
            if left in self.words and right in self.words:
                found.add(f"{left} {right}")
        found.discard(word)
        return found


def _match_case(candidate: str, original: str) -> str:
    if original.isupper() and len(original) > 1:
        return candidate.upper()
    if original[:1].isupper():
        return candidate[:1].upper() + candidate[1:]
    return candidate


def _needs_fix(token: str, lexicon: Lexicon) -> bool:
    match = _TOKEN.match(token)
    if not match:
        return False
    _, core, after = match.groups()
    return not (
        len(core) < _MIN_LENGTH
        or core in lexicon
        or "'" in core
        or "-" in core
        or after.startswith("-")  # 行尾斷字
    )


def _lookalike_candidates(token: str, lexicon: Lexicon) -> list[str]:
    """細長筆畫認錯的候選（整個 token）：`!` 常被認成 l、I，單獨的 I 常被認成 [、l。

    Cheesel → Cheese!、`[ want` → `I want`。一樣要經過 CTC 重新評分才會換。
    """
    if token in _LOOKS_LIKE_I:
        return ["I"]
    match = _TOKEN.match(token)
    if not match:
        return []
    before, core, after = match.groups()
    if len(core) >= 2 and core[-1] in _LOOKS_LIKE_BANG and core not in lexicon:  # Cheesel
        stem = core[:-1]
        if stem in lexicon and (len(stem) > 1 or stem.lower() in _SINGLE_LETTER_WORDS):
            return [f"{before}{stem}!{after}"]
    return []


def correct_line(
    text: str,
    log_probs: npt.NDArray[np.float64],
    lexicon: Lexicon,
    bonus: float = DEFAULT_BONUS,
) -> str:
    """逐字檢查不在單字表的字，候選換進整行重新算 CTC 分數，夠好才換。

    行尾以連字號結尾的字（換行斷字，例如 `exam-`）不修，留給段落接回時處理。
    `!` 和 I 認成 l、[ 這類細長筆畫的錯也一起試（見 `_lookalike_candidates`）。
    """
    tokens = text.split(" ")
    if not any(
        _needs_fix(token, lexicon) or _lookalike_candidates(token, lexicon) for token in tokens
    ):
        return text
    current = ctc_log_likelihood(log_probs, text)
    if current == float("-inf"):
        return text
    budget = MAX_EVALUATIONS_PER_LINE
    # 從後面往前修：拆字（Welook → We look）只會影響後面的位置，前面的索引不變
    for index in reversed(range(len(tokens))):
        words = _lookalike_candidates(tokens[index], lexicon)
        match = _TOKEN.match(tokens[index])
        if match and _needs_fix(tokens[index], lexicon):
            before, core, after = match.groups()
            # 排序：結果可重現
            words += [
                before + _match_case(c, core) + after
                for c in sorted(lexicon.candidates(core.lower()))
            ]
        if not words:
            continue
        best_text, best_score = None, current  # 候選要加上 bonus 後勝過原文
        if len(words) > budget:
            break  # 預算用完：剩下的字（越往前）保持原樣
        budget -= len(words)
        for word in words:
            trial = " ".join([*tokens[:index], word, *tokens[index + 1 :]])
            score = ctc_log_likelihood(log_probs, trial)
            if score + bonus > best_score:
                best_text, best_score = trial, score + bonus
        if best_text is not None:
            tokens = best_text.split(" ")
            current = best_score - bonus
    return " ".join(tokens)


def load_lexicon(path: Path) -> Lexicon:
    """從後端的字典檔（dictionary.sqlite）讀單字表：詞條加上變化形（went、looked…）。"""
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        words = [row[0] for row in connection.execute("SELECT word FROM entries")]
        words += [row[0] for row in connection.execute("SELECT form FROM forms")]
    finally:
        connection.close()
    return Lexicon.from_words(words)
