"""離線英翻中：Helsinki-NLP opus-mt-en-zh（轉成 CTranslate2 格式）＋ OpenCC 轉台灣繁體。

模型檔不進 git；docker compose 唯讀掛載，部署到 Hugging Face Space 時才放進映像（Space 不能掛載）。
路徑用環境變數 ELENS_TRANSLATE_MODEL 指定（預設 models/opus-mt-en-zh-ct2）。
第一次翻譯才載入；找不到模型時回報無法使用，不影響辨識與查字。
"""

from __future__ import annotations

import difflib
import os
import re
import threading
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Protocol

DEFAULT_TRANSLATE_MODEL = Path("models/opus-mt-en-zh-ct2")
# opus-mt-en-zh 一個模型能翻多種中文，句首要加目標語言標記；繁體輸出再交給 OpenCC 修成台灣用詞
_TARGET_TOKEN = ">>cmn_Hant<<"  # noqa: S105  # 語言標記，不是密碼
_MAX_SOURCE_TOKENS = 400  # Marian 模型的位置上限是 512，留點空間
_MAX_DECODING_LENGTH = 256
_BEAM_SIZE = 4
_MAX_CHUNK_WORDS = 120  # 長句（OCR 漏掉句點時常見）每這麼多字切一段，避免超過模型長度被截掉
_WAIT_SECONDS = 30.0  # 前一個翻譯還沒做完時最多等這麼久，不讓請求無限排隊佔住執行緒

# 句子結尾（. ! ? 加上可能的引號）後面接空白、再接大寫或引號開頭，就切成新句子
_SENTENCE_END = re.compile(r"([.!?][\"'”’)]?)\s+(?=[\"“‘(]?[A-Z0-9])")
# 中文後面的半形標點換成全形（模型常輸出「什麼?」）
_HALF_PUNCT = {",": "，", "?": "？", "!": "！", ":": "：", ";": "；"}
_CJK_THEN_PUNCT = re.compile(r"(?<=[㐀-鿿＀-￯])([,?!:;])")


# 譯文裡殘留的英文字（模型不認得的字會照抄，還可能拼錯：dungarees → dungareses）
_LEFTOVER = re.compile(r"[A-Za-z][A-Za-z'-]*")
_MIN_LEFTOVER = 3  # 太短的不處理（a、TV）
_MATCH_CUTOFF = 0.75  # 和原文單字的相似度至少這麼高，才當作同一個字
_PART_OF_SPEECH = re.compile(r"^(?:[a-z]+\.\s*|&\s*)+")  # 詞性「n. 」「vt. & vi. 」
_LABEL = re.compile(r"\[[^\]]*\]|\([^)]*\)|（[^）]*）")  # 「[伊斯蘭教]」這類標注


class TranslatorUnavailableError(RuntimeError):
    """翻譯模型不存在或無法載入。"""


class TranslatorBusyError(RuntimeError):
    """前一個翻譯還在跑，等太久。"""


class ParagraphTranslator(Protocol):
    def __call__(self, paragraphs: Sequence[str]) -> list[str]: ...


def split_sentences(paragraph: str) -> list[str]:
    """把一段切成句子；模型一次只看一句效果最好，也避免超過長度上限。"""
    text = " ".join(paragraph.split())
    # 前面已把所有空白（含換行）壓成單一空格，換行可以當切點記號
    sentences = [part for part in _SENTENCE_END.sub(r"\1\n", text).split("\n") if part]
    chunks: list[str] = []
    for sentence in sentences:
        words = sentence.split(" ")
        chunks.extend(
            " ".join(words[i : i + _MAX_CHUNK_WORDS])
            for i in range(0, len(words), _MAX_CHUNK_WORDS)
        )
    return chunks


def tidy_chinese(text: str) -> str:
    """中文字後面的半形標點換成全形，並去掉中文字之間多出來的空白。"""
    text = _CJK_THEN_PUNCT.sub(lambda m: _HALF_PUNCT[m.group(1)], text)
    return re.sub(r"(?<=[㐀-鿿，。！？：；、])\s+(?=[㐀-鿿])", "", text).strip()


def first_gloss(meanings: Sequence[str]) -> str | None:
    """字典意思的第一個詞：「n. 粗藍布, 勞動布」→「粗藍布」；去掉詞性和方括號標注。"""
    for meaning in meanings:
        text = _LABEL.sub("", _PART_OF_SPEECH.sub("", meaning.strip()))
        first = re.split(r"[,;，；]", text)[0].strip()
        if first:
            return first
    return None


def replace_leftover_english(source: str, chinese: str, gloss: Callable[[str], str | None]) -> str:
    """把譯文裡殘留的英文字換掉。

    找原文裡最像的單字：原文是小寫的一般字就換成字典的中文（查不到就用原文的正確拼法）；
    原文只以大寫開頭出現的，多半是人名地名，保留原文拼法。全大寫的縮寫（CEO）和太短的字不動。
    """
    words: dict[str, str] = {}
    for word in _LEFTOVER.findall(source):
        key = word.lower()
        if key not in words or word.islower():  # 有小寫出現過就記小寫，代表是一般字
            words[key] = word

    def fix(match: re.Match[str]) -> str:
        found = match.group(0)
        if len(found) < _MIN_LEFTOVER or found.isupper():
            return found
        close = difflib.get_close_matches(found.lower(), list(words), n=1, cutoff=_MATCH_CUTOFF)
        if not close:
            return found
        original = words[close[0]]
        if not original.islower():
            return original
        return gloss(original) or original

    return tidy_chinese(_LEFTOVER.sub(fix, chinese))


def make_paragraph_translator(
    translate_sentences: Callable[[list[str]], list[str]],
) -> ParagraphTranslator:
    """把「一批句子 → 一批譯文」包成「一批段落 → 一批段落譯文」：所有句子一起翻，再依段落接回。"""

    def translate(paragraphs: Sequence[str]) -> list[str]:
        sentences = [split_sentences(p) for p in paragraphs]
        flat = [s for group in sentences for s in group]
        outputs = iter(translate_sentences(flat) if flat else [])
        return [tidy_chinese("".join(next(outputs) for _ in group)) for group in sentences]

    return translate


def _load_ctranslate2(model_dir: Path) -> Callable[[list[str]], list[str]]:
    try:
        import ctranslate2  # type: ignore[import-untyped]
        import opencc  # type: ignore[import-untyped]
        import sentencepiece
    except ImportError as error:
        raise TranslatorUnavailableError("翻譯套件沒有安裝") from error

    needed = [model_dir / name for name in ("model.bin", "source.spm", "target.spm")]
    missing = [path.name for path in needed if not path.is_file()]
    if missing:
        raise TranslatorUnavailableError("找不到翻譯模型檔，請先下載並設定 ELENS_TRANSLATE_MODEL")
    try:
        source = sentencepiece.SentencePieceProcessor(model_file=str(model_dir / "source.spm"))
        target = sentencepiece.SentencePieceProcessor(model_file=str(model_dir / "target.spm"))
        model = ctranslate2.Translator(str(model_dir), device="cpu", compute_type="int8")
    except (RuntimeError, OSError, ValueError) as error:
        raise TranslatorUnavailableError("翻譯模型無法載入") from error
    to_taiwan = opencc.OpenCC("s2twp")  # 簡體字轉繁體，並換成台灣用詞（软件 → 軟體）

    def translate_sentences(sentences: list[str]) -> list[str]:
        batch = [
            [_TARGET_TOKEN, *source.encode(s, out_type=str)[:_MAX_SOURCE_TOKENS]] for s in sentences
        ]
        results = model.translate_batch(
            batch,
            beam_size=_BEAM_SIZE,
            max_batch_size=16,
            max_decoding_length=_MAX_DECODING_LENGTH,
        )
        return [str(to_taiwan.convert(target.decode(r.hypotheses[0]))) for r in results]

    return translate_sentences


class Translator:
    """第一次用到才載入模型（約 80 MB）；同一時間只翻一個請求，避免 CPU 被搶光。"""

    def __init__(
        self, loader: Callable[[], ParagraphTranslator], wait_seconds: float = _WAIT_SECONDS
    ) -> None:
        self._loader = loader
        self._loaded: ParagraphTranslator | None = None
        self._lock = threading.Lock()
        self._wait_seconds = wait_seconds

    def __call__(self, paragraphs: Sequence[str]) -> list[str]:
        if not self._lock.acquire(timeout=self._wait_seconds):
            raise TranslatorBusyError("翻譯忙碌中，請稍後再試")
        try:
            if self._loaded is None:
                self._loaded = self._loader()
            return self._loaded(paragraphs)
        finally:
            self._lock.release()


def default_translator(model_dir: Path | None = None) -> Translator:
    path = model_dir or Path(os.environ.get("ELENS_TRANSLATE_MODEL", DEFAULT_TRANSLATE_MODEL))
    return Translator(lambda: make_paragraph_translator(_load_ctranslate2(path)))
