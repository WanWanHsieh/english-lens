"""判斷一行辨識結果像不像英文。

書頁上的圖示、數字標題、中文字被切成「行」時，辨識器還是會硬吐出字母，
例如「E /)」「RD 7」「I L IG IE 7」。這些行混進全文就對不上書上的行，所以先濾掉。
"""

import re
from collections.abc import Callable

_TOKEN = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)?")

# 兩個字母以下的「字」大多是亂碼碎片（字典裡也收了很多縮寫），只認這些常用短字
SHORT_WORDS = frozenset(
    [
        "a",
        "i",
        "am",
        "an",
        "as",
        "at",
        "be",
        "by",
        "do",
        "go",
        "he",
        "hi",
        "if",
        "in",
        "is",
        "it",
        "me",
        "mr",
        "ms",
        "my",
        "no",
        "of",
        "oh",
        "ok",
        "on",
        "or",
        "so",
        "to",
        "up",
        "us",
        "we",
    ]
)

# 一行裡至少要有這個比例的字母屬於認得的英文單字
MIN_KNOWN_RATIO = 0.6


def _known(token: str, is_word: Callable[[str], bool]) -> bool:
    if len(token) <= 2:
        return token.lower() in SHORT_WORDS
    # 首字大寫、其餘小寫：多半是人名、地名、品牌（Instagram、Chen），字典裡沒有也算；
    # 亂碼通常是全大寫或零碎字母，不會長這樣
    return is_word(token) or (token[0].isupper() and token[1:].islower())


def looks_english(text: str, is_word: Callable[[str], bool]) -> bool:
    """`is_word` 查字典：單字（含變化形）在字典裡就回 True。"""
    tokens = _TOKEN.findall(text)
    letters = sum(len(token) for token in tokens)
    if letters < 2:  # 只有符號、數字或單一字母
        return False
    known = sum(len(token) for token in tokens if _known(token, is_word))
    return known >= MIN_KNOWN_RATIO * letters
