"""合成資料的文字來源：說明文件段落、多益例句、多益句型、數字格式。"""

from __future__ import annotations

import random
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from pydoc_data.topics import topics

from elens_ml.charset import is_supported, normalize
from elens_ml.synth.templates import template_sentence

_MIN_PARAGRAPH_CHARS = 20
_MIN_LETTER_RATIO = 0.7  # 字母比例太低的多半是程式碼或表格
_MONTHS = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)  # fmt: skip


def load_sentences() -> list[str]:
    """從 `pydoc_data.topics` 取出看起來像一般文字的段落。

    縮排開頭的段落是程式碼範例，直接略過；含字元集以外字元的段落也略過。
    說明文件用 `*強調*` 標記重點，一般文章不會出現，所以先拿掉星號。
    """
    sentences: list[str] = []
    for document in topics.values():
        for paragraph in re.split(r"\n\s*\n", document):
            if not paragraph.strip() or paragraph.startswith((" ", "\t")):
                continue
            text = normalize(paragraph.replace("*", ""))
            if len(text) < _MIN_PARAGRAPH_CHARS or not is_supported(text):
                continue
            letters = sum(char.isalpha() for char in text)
            if letters / len(text) < _MIN_LETTER_RATIO:
                continue
            sentences.append(text)
    return sentences


def _number_text(rng: random.Random) -> str:
    """文章常見的數字格式：價格、時間、日期、房號、百分比、電話。"""
    makers: tuple[Callable[[], str], ...] = (
        lambda: f"${rng.randint(1, 9999)}.{rng.randint(0, 99):02d}",
        lambda: (
            f"{rng.randint(1, 12)}:{rng.choice(('00', '15', '30', '45'))} "
            f"{rng.choice(('a.m.', 'p.m.'))}"
        ),
        lambda: f"{rng.choice(_MONTHS)} {rng.randint(1, 28)}, {rng.randint(1990, 2030)}",
        lambda: f"Room {rng.randint(100, 999)}",
        lambda: f"{rng.randint(1, 100)}%",
        lambda: f"({rng.randint(100, 999)}) {rng.randint(100, 999)}-{rng.randint(1000, 9999)}",
    )
    return rng.choice(makers)()


def load_toeic_examples() -> list[str]:
    """多益例句（從使用者自己的 toeic-app 單字資料複製而來）：自然的商務英文短句。"""
    path = Path(__file__).parent / "texts" / "toeic_examples.txt"
    return [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


@dataclass(frozen=True)
class TextSampler:
    """依比例從幾種來源取一段文字，當成一行文字圖片的內容。

    來源：數字格式、多益句型產生器、多益例句（`extra_sentences`）、一般說明文字（`sentences`）。
    另有少量樣本轉成全大寫或每字首大寫，模擬標題。
    """

    sentences: Sequence[str]
    extra_sentences: Sequence[str] = ()
    min_len: int = 3
    max_len: int = 48
    number_ratio: float = 0.2
    template_ratio: float = 0.25
    extra_ratio: float = 0.15
    upper_ratio: float = 0.03
    title_ratio: float = 0.05

    def __post_init__(self) -> None:
        if not self.sentences:
            raise ValueError("sentences 不能是空的")
        if not 1 <= self.min_len <= self.max_len:
            raise ValueError("需要 1 <= min_len <= max_len")
        ratios = (self.number_ratio, self.template_ratio, self.extra_ratio)
        if any(r < 0 for r in ratios) or sum(ratios) > 1:
            raise ValueError("各來源比例要 >= 0，且加總不能超過 1")
        if self.upper_ratio < 0 or self.title_ratio < 0 or self.upper_ratio + self.title_ratio > 1:
            raise ValueError("upper_ratio、title_ratio 要 >= 0，且加總不能超過 1")

    def sample(self, rng: random.Random) -> str:
        return self._change_case(self._pick_text(rng), rng)

    def _pick_text(self, rng: random.Random) -> str:
        roll = rng.random()
        if roll < self.number_ratio:
            return _number_text(rng)
        roll -= self.number_ratio
        if roll < self.template_ratio:
            return self._window(template_sentence(rng), rng, from_start_ratio=0.6)
        roll -= self.template_ratio
        if roll < self.extra_ratio and self.extra_sentences:
            return self._window(rng.choice(self.extra_sentences), rng, from_start_ratio=0.6)
        return self._window(rng.choice(self.sentences), rng, from_start_ratio=0.2)

    def _window(self, text: str, rng: random.Random, from_start_ratio: float) -> str:
        """從句子中切出一段；有一定機率從句首開始，保留句首大寫。"""
        words = text.split()
        start = 0 if rng.random() < from_start_ratio else rng.randrange(len(words))
        target = rng.randint(self.min_len, self.max_len)
        picked: list[str] = []
        length = 0
        for word in words[start:]:
            extra = len(word) + (1 if picked else 0)
            if picked and length + extra > target:
                break
            picked.append(word)
            length += extra
        # 單一個超長的字（例如網址）直接截斷
        return " ".join(picked)[: self.max_len]

    def _change_case(self, text: str, rng: random.Random) -> str:
        roll = rng.random()
        if roll < self.upper_ratio:
            return text.upper()
        if roll < self.upper_ratio + self.title_ratio:
            return " ".join(word[:1].upper() + word[1:] for word in text.split(" "))
        return text
