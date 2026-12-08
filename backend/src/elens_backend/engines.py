"""辨識引擎：「我的模型」（CRNN）、Tesseract、自動（CRNN 沒把握的行改用 Tesseract）。

第一次用到才載入，之後重複使用。
"""

from __future__ import annotations

import logging
import os
import re
import subprocess
import threading
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Literal

from PIL import Image

from elens_backend.dictionary import DEFAULT_DICTIONARY
from elens_backend.pipeline import LineRecognizer, TaggedText
from elens_ml.evaluate import (
    ImageRecognizer,
    ScoredRecognizer,
    crnn_scored_recognizer,
    find_tesseract,
    tesseract_image_recognizer,
)
from elens_ml.lexicon import Lexicon, load_lexicon

logger = logging.getLogger(__name__)

# 寫成元組常數：`except A, B:` 只有 Python 3.14 支援，HF Space 跑的是 3.12
_TESSERACT_ERRORS = (subprocess.SubprocessError, OSError)

EngineName = Literal["auto", "crnn", "tesseract"]
DEFAULT_MODEL_PATH = Path("models/crnn-hand2.keras")
# 「自動」引擎：哪些行改用 Tesseract（在 B-MOD 驗證組與威利書照片上調出來，見 README）
AUTO_MAX_CONFIDENCE = 0.98  # CRNN 信心分數低於這個值才考慮換
AUTO_MIN_TESSERACT_WORDS = 0.9  # Tesseract 的結果至少九成是字典裡的字
AUTO_MAX_CRNN_WORDS = 0.85  # CRNN 的結果字典單字比例不超過這個值
AUTO_LENGTH_TOLERANCE = 0.15  # 兩個結果的長度差不能超過 15%（Tesseract 在模糊照片上常整段漏字）


class EngineUnavailableError(RuntimeError):
    """引擎無法使用（模型檔不存在、沒裝 Tesseract）。"""


class Engines:
    """依名稱取得辨識引擎；載入很慢（CRNN 要載 TensorFlow），所以延後到第一次使用。"""

    def __init__(self, factories: Mapping[str, Callable[[], LineRecognizer]]) -> None:
        self._factories = dict(factories)
        self._loaded: dict[str, LineRecognizer] = {}
        self._lock = threading.Lock()

    def get(self, name: str) -> LineRecognizer:
        with self._lock:
            if name not in self._loaded:
                if name not in self._factories:
                    raise EngineUnavailableError(f"沒有這個辨識引擎：{name}")
                self._loaded[name] = self._factories[name]()
            return self._loaded[name]


def _serialized[R](
    recognize: Callable[[Sequence[Image.Image]], list[R]],
) -> Callable[[Sequence[Image.Image]], list[R]]:
    """同一時間只讓一個請求使用模型，避免多執行緒同時呼叫 Keras。"""
    lock = threading.Lock()

    def wrapper(images: Sequence[Image.Image]) -> list[R]:
        with lock:
            return recognize(images)

    return wrapper


def _with_pipe_as_i(recognize: ImageRecognizer) -> ImageRecognizer:
    """Tesseract 常把單獨的 I 認成 |（`| want to see it!`）；英文內文幾乎不會出現單獨的 |。

    只用在網站，不影響 README 成績表裡 Tesseract 的評估（那是 Tesseract 原本的輸出）。
    """

    def wrapper(images: Sequence[Image.Image]) -> list[str]:
        return [
            " ".join("I" if word == "|" else word for word in text.split(" "))
            for text in recognize(images)
        ]

    return wrapper


def dictionary_word_ratio(text: str, lexicon: Lexicon) -> float:
    """一行文字裡，有幾成的字在字典裡（去掉標點、數字；沒有字時是 0）。"""
    words = [w for w in (re.sub(r"[^A-Za-z]", "", token) for token in text.split()) if w]
    return sum(w in lexicon for w in words) / len(words) if words else 0.0


def prefer_tesseract(
    crnn_text: str, confidence: float, tesseract_text: str, lexicon: Lexicon
) -> bool:
    """CRNN 沒把握、Tesseract 的結果明顯更像英文、而且沒有漏字時，才改用 Tesseract。

    只看信心分數不夠：模糊的手機照片 CRNN 也沒把握，但 Tesseract 錯得更多。
    """
    if confidence >= AUTO_MAX_CONFIDENCE or not tesseract_text.strip():
        return False
    length = len(crnn_text)
    if (
        not (1 - AUTO_LENGTH_TOLERANCE) * length
        <= len(tesseract_text)
        <= (1 + AUTO_LENGTH_TOLERANCE) * length
    ):
        return False
    return (
        dictionary_word_ratio(tesseract_text, lexicon) >= AUTO_MIN_TESSERACT_WORDS
        and dictionary_word_ratio(crnn_text, lexicon) <= AUTO_MAX_CRNN_WORDS
    )


def auto_recognizer(
    crnn: ScoredRecognizer, tesseract: ImageRecognizer, lexicon: Lexicon
) -> LineRecognizer:
    """每行先用 CRNN；沒把握的行再請 Tesseract 辨識，符合 `prefer_tesseract` 才採用。"""

    def recognize(images: Sequence[Image.Image]) -> list[TaggedText]:
        scored = crnn(images)
        results = [TaggedText(text, "crnn") for text, _ in scored]
        # 先用不必跑 Tesseract 的兩個條件篩掉，模糊照片上可少呼叫大半的 Tesseract
        unsure = [
            i
            for i, (text, confidence) in enumerate(scored)
            if confidence < AUTO_MAX_CONFIDENCE
            and dictionary_word_ratio(text, lexicon) <= AUTO_MAX_CRNN_WORDS
        ]
        if unsure:
            try:
                second = tesseract([images[i] for i in unsure])
            except _TESSERACT_ERRORS:
                # Tesseract 逾時或執行失敗：CRNN 已經認好了，不讓整頁失敗
                logger.warning("自動引擎：Tesseract 失敗，改用 CRNN 的結果", exc_info=True)
                return results
            for i, text in zip(unsure, second, strict=True):
                crnn_text, confidence = scored[i]
                if prefer_tesseract(crnn_text, confidence, text, lexicon):
                    results[i] = TaggedText(text, "tesseract")
        return results

    return recognize


def default_engines(model_path: Path | None = None) -> Engines:
    """模型路徑可用環境變數 ELENS_MODEL_PATH 指定；Tesseract 依 TESSERACT_CMD、PATH 尋找。

    沒有 Tesseract 或字典時，「自動」就只用 CRNN。
    """
    path = model_path or Path(os.environ.get("ELENS_MODEL_PATH", DEFAULT_MODEL_PATH))
    scored_cache: list[ScoredRecognizer] = []
    # 用查字的同一份字典當單字表修正辨識結果（黏字、錯一個字母）；字典還沒建就只用貪婪解碼
    lexicon_cache: list[Lexicon | None] = []

    def load_dictionary() -> Lexicon | None:
        if not lexicon_cache:
            found = DEFAULT_DICTIONARY.is_file()
            lexicon_cache.append(load_lexicon(DEFAULT_DICTIONARY) if found else None)
        return lexicon_cache[0]

    def load_scored() -> ScoredRecognizer:
        # 「我的模型」和「自動」共用同一個已載入的模型（呼叫端 Engines 已上鎖）
        if not scored_cache:
            if not path.is_file():
                raise EngineUnavailableError(f"找不到模型檔 {path}")
            lexicon = load_dictionary()
            scored_cache.append(_serialized(crnn_scored_recognizer(path, lexicon=lexicon)))
        return scored_cache[0]

    def load_crnn() -> ImageRecognizer:
        scored = load_scored()

        def recognize(images: Sequence[Image.Image]) -> list[str]:
            return [text for text, _ in scored(images)]

        return recognize

    def load_tesseract() -> ImageRecognizer:
        executable = find_tesseract()
        if executable is None:
            raise EngineUnavailableError("找不到 Tesseract，請安裝或設定 TESSERACT_CMD")
        return _with_pipe_as_i(tesseract_image_recognizer(executable))

    def load_auto() -> LineRecognizer:
        scored = load_scored()
        executable = find_tesseract()
        lexicon = load_dictionary()
        if executable is None or lexicon is None:
            return lambda images: [TaggedText(text, "crnn") for text, _ in scored(images)]
        tesseract = _with_pipe_as_i(tesseract_image_recognizer(executable))
        return auto_recognizer(scored, tesseract, lexicon)

    return Engines({"auto": load_auto, "crnn": load_crnn, "tesseract": load_tesseract})
