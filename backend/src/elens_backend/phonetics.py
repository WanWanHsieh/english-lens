"""音標處理：把 ECDICT 的舊式音標整理成標準 IPA，再由 IPA 近似換算成 KK。

ECDICT 的音標混著兩種寫法：
- 舊式英式（多數）：i 代表 ɪ、i: 代表 iː、ә（西里爾字母）代表 ə、єә 代表 eə、' 和 . 標重音。
- 新式 IPA（少數）：已經用 ɪ、ʊ、ː、ˈ。
新舊混用時只看有沒有新式專用的符號來判斷，判斷錯的少數字仍會被標成「近似」。
"""

from __future__ import annotations

import re
from collections.abc import Mapping

# 新式 IPA 才會出現的符號：有這些就不要把 i、u 當成短母音
_MODERN_MARKERS = frozenset("ɪʊːˈɜ")

_COMMON = {
    "ә": "ə",
    "є": "e",
    "ε": "e",
    "'": "ˈ",
    "ˊ": "ˈ",
    ".": "ˌ",
    ",": "ˌ",
    "g": "ɡ",
}

_OLD_STYLE = {
    **_COMMON,
    "әu": "əʊ",
    "əu": "əʊ",
    "ou": "oʊ",
    "ei": "eɪ",
    "ai": "aɪ",
    "au": "aʊ",
    "ɔi": "ɔɪ",
    "ɒi": "ɔɪ",
    "iә": "ɪə",
    "iə": "ɪə",
    "єә": "eə",
    "εә": "eə",
    "eә": "eə",
    "ɛә": "eə",
    "єə": "eə",
    "εə": "eə",
    "ɛə": "eə",
    "uә": "ʊə",
    "uə": "ʊə",
    "i:": "iː",
    "u:": "uː",
    "ɑ:": "ɑː",
    "a:": "ɑː",
    "ɒ:": "ɔː",
    "ɔ:": "ɔː",
    "ә:": "ɜː",
    "ə:": "ɜː",
    "i": "ɪ",
    "u": "ʊ",
    "ɔ": "ɒ",
}

_MODERN_STYLE = {**_COMMON, ":": "ː", "ɒ:": "ɔː", "ɒː": "ɔː"}

# 整理後允許出現的符號；出現其他符號（中文雜字、問號等）就當作沒有音標
_IPA_SYMBOLS = frozenset("abdefhijklmnoprstuvwxzæðŋɑɒɔəɚɛɜɝɡɪʃʊʌʒθˈˌː")

_PARENTHESES = re.compile(r"\([^)]*\)|（[^）]*）")
_VARIANT_SPLIT = re.compile(r"[;；]|[.,]\s|\s")


def _translate(text: str, table: Mapping[str, str]) -> str:
    """由左到右、先比兩個字元再比一個字元地替換。"""
    out: list[str] = []
    i = 0
    while i < len(text):
        pair = text[i : i + 2]
        if len(pair) == 2 and pair in table:
            out.append(table[pair])
            i += 2
        else:
            out.append(table.get(text[i], text[i]))
            i += 1
    return "".join(out)


def normalize_ipa(raw: str) -> str | None:
    """把 ECDICT 的音標整理成標準 IPA（英式）；看不懂的回傳 None。

    列了多種念法時只取第一個（dance 的「dæns. dɑ:ns」取 dæns）。
    """
    text = _PARENTHESES.sub("", raw.replace("\xa0", " ")).strip().strip("[]/").strip()
    text = _VARIANT_SPLIT.split(text, maxsplit=1)[0].rstrip(".,")  # 開頭的 . , 是次重音，要留著
    if not text or text.startswith("-"):
        return None
    table = _MODERN_STYLE if _MODERN_MARKERS & set(text) else _OLD_STYLE
    ipa = _translate(text, table)
    if not set(ipa) <= _IPA_SYMBOLS or not any(ch.isalpha() for ch in ipa):
        return None
    return ipa


# ---- IPA → KK ----

_IPA_TOKENS = (
    "eɪ", "aɪ", "aʊ", "ɔɪ", "əʊ", "oʊ", "ɪə", "eə", "ɛə", "ʊə",
    "iː", "uː", "ɑː", "ɔː", "ɜː",
)  # fmt: skip

_KK_OF = {
    "iː": "i",
    "i": "ɪ",
    "e": "ɛ",
    "ɑː": "ɑ",
    "ɒ": "ɑ",
    "ɔː": "ɔ",
    "uː": "u",
    "ɜː": "ɝ",
    "ɜ": "ɝ",
    "eɪ": "e",
    "əʊ": "o",
    "oʊ": "o",
    "ɡ": "g",
    "ˈ": "ˋ",
    "ː": "",
}
# 英式的「母音＋ə」在美式是捲舌音（near、hair、tour）
_CENTERING = {"ɪə": "ɪ", "eə": "ɛ", "ɛə": "ɛ", "ʊə": "ʊ"}
_CENTERING_KEEP = {"ɪə": "ɪə", "eə": "ɛə", "ɛə": "ɛə", "ʊə": "ʊə"}  # 拼字沒有 r（idea）
_VOWELS = frozenset("iɪeɛæaɑɒɔoʊuʌəɚɜɝ")
_AR_SPELLING = re.compile(r"ar")
_OR_SPELLING = re.compile(r"oar|our|oor|or|(?<=w)ar")
_ER_ENDING = re.compile(r"(er|or|ar|our|ure|re|yr)(s|es|'s)?$")


def _tokenize(ipa: str) -> list[str]:
    tokens: list[str] = []
    i = 0
    while i < len(ipa):
        pair = ipa[i : i + 2]
        if pair in _IPA_TOKENS:
            tokens.append(pair)
            i += 2
        else:
            tokens.append(ipa[i])
            i += 1
    return tokens


def ipa_to_kk(ipa: str, word: str) -> str:
    """由英式 IPA 近似換算成 KK，美式捲舌音參考拼字補上。

    英式不念的 r 只在拼字裡還有「沒對到音標的 r」時才補，避免 various 這類字補出多餘的 r。
    英美念法本身不同的字（dance 的 ɑː 與 æ）換算不出來，所以結果一律只能當「近似」。
    """
    spelling = word.lower()
    tokens = _tokenize(ipa)
    r_left = max(0, spelling.count("r") - tokens.count("r"))  # 英式沒念出來的 r
    ar_left = len(_AR_SPELLING.findall(spelling))
    or_left = len(_OR_SPELLING.findall(spelling))
    last_vowel = max((i for i, t in enumerate(tokens) if t[0] in _VOWELS), default=-1)
    ending = _ER_ENDING.search(spelling)
    # 字尾 -er/-or 的 r 先留給最後的 ə（author 的 or 不給前面的 ɔː、higher 是 aɪɚ 不是 aɪr）
    final_er = ending is not None and last_vowel >= 0 and tokens[last_vowel] == "ə"
    if final_er and ending is not None and tokens[last_vowel - 1 : last_vowel] in (["aɪ"], ["aʊ"]):
        final_er = ending.group(1) == "er"  # higher → aɪɚ；fire、hour → aɪr、aʊr
    if final_er and ending is not None:
        if ending.group(1) in {"or", "our"}:
            or_left = max(0, or_left - 1)
        elif ending.group(1) == "ar":
            ar_left = max(0, ar_left - 1)
    reserved = 1 if final_er and r_left > 0 else 0
    out: list[str] = []
    for i, sound in enumerate(tokens):
        following = tokens[i + 1] if i + 1 < len(tokens) else ""
        is_final_er = final_er and i == last_vowel
        add_r = r_left - (0 if is_final_er else reserved) > 0 and following != "r"
        if sound in _CENTERING and following == "r":
            out.append(_CENTERING[sound])  # various：veərɪəs → vɛrɪəs
            continue
        if sound in _CENTERING:
            if not add_r:
                out.append(_CENTERING_KEEP[sound])
                continue
            out.append(_CENTERING[sound] + "r")
        elif is_final_er and add_r:
            out.append("ɚ")
        elif sound == "ə" and i > 0 and tokens[i - 1] in {"aɪ", "aʊ"} and add_r:
            out.append("r")  # fire、hour：aɪə → aɪr
        elif sound == "ɑː" and ar_left and add_r:
            ar_left -= 1
            out.append("ɑr")
        elif sound == "ɔː" and or_left and add_r:
            or_left -= 1
            out.append("ɔr")
        else:
            out.append(_KK_OF.get(sound, sound))
            continue
        r_left -= 1
    return "[" + "".join(out) + "]"
