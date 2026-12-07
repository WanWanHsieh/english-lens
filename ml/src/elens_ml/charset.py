"""辨識模型能輸出的字元集，以及把文字整理成字元集內的形式。"""

from __future__ import annotations

import string
from collections.abc import Sequence

PUNCTUATION = "!\"#$%&'()*+,-./:;=?@[]"
CHARSET = string.ascii_letters + string.digits + PUNCTUATION + " "
_CHARSET_LOOKUP = frozenset(CHARSET)

# 排版常見的 Unicode 標點換成鍵盤上的 ASCII 版本
_UNICODE_MAP = str.maketrans(
    {
        "‘": "'",
        "’": "'",
        "“": '"',
        "”": '"',
        "–": "-",
        "—": "-",
        " ": " ",
        "…": "...",
    }
)


def normalize(text: str) -> str:
    """換掉排版用標點，並把連續空白（含換行）合併成一個空格。"""
    return " ".join(text.translate(_UNICODE_MAP).split())


def is_supported(text: str) -> bool:
    """文字裡的每個字元都在字元集內。"""
    return all(char in _CHARSET_LOOKUP for char in text)


# CTC 需要一個「空白」類別（blank）：模型在兩個字元之間、或同一字元連續出現時輸出它。
# 這裡固定把 blank 放在索引 0，字元依序從 1 開始。
BLANK_INDEX = 0
NUM_CLASSES = len(CHARSET) + 1
_CHAR_TO_INDEX = {char: index + 1 for index, char in enumerate(CHARSET)}


def encode(text: str) -> list[int]:
    """文字 → 類別索引（1 起算）。遇到字元集外的字元直接報錯，避免訓練資料被默默改掉。"""
    try:
        return [_CHAR_TO_INDEX[char] for char in text]
    except KeyError as error:
        raise ValueError(f"字元 {error.args[0]!r} 不在字元集內") from error


def decode(indices: Sequence[int]) -> str:
    """類別索引 → 文字，略過 blank。"""
    return "".join(CHARSET[index - 1] for index in indices if index != BLANK_INDEX)
