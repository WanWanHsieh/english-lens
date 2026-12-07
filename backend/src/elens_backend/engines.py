"""辨識引擎：「我的模型」（CRNN）和 Tesseract。第一次用到才載入，之後重複使用。"""

from __future__ import annotations

import os
import threading
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Literal

from PIL import Image

from elens_backend.dictionary import DEFAULT_DICTIONARY
from elens_ml.evaluate import (
    ImageRecognizer,
    crnn_image_recognizer,
    find_tesseract,
    tesseract_image_recognizer,
)
from elens_ml.lexicon import load_lexicon

EngineName = Literal["crnn", "tesseract"]
DEFAULT_MODEL_PATH = Path("models/crnn-bmod.keras")


class EngineUnavailableError(RuntimeError):
    """引擎無法使用（模型檔不存在、沒裝 Tesseract）。"""


class Engines:
    """依名稱取得辨識引擎；載入很慢（CRNN 要載 TensorFlow），所以延後到第一次使用。"""

    def __init__(self, factories: Mapping[str, Callable[[], ImageRecognizer]]) -> None:
        self._factories = dict(factories)
        self._loaded: dict[str, ImageRecognizer] = {}
        self._lock = threading.Lock()

    def get(self, name: str) -> ImageRecognizer:
        with self._lock:
            if name not in self._loaded:
                if name not in self._factories:
                    raise EngineUnavailableError(f"沒有這個辨識引擎：{name}")
                self._loaded[name] = self._factories[name]()
            return self._loaded[name]


def _serialized(recognize: ImageRecognizer) -> ImageRecognizer:
    """同一時間只讓一個請求使用模型，避免多執行緒同時呼叫 Keras。"""
    lock = threading.Lock()

    def wrapper(images: Sequence[Image.Image]) -> list[str]:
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


def default_engines(model_path: Path | None = None) -> Engines:
    """模型路徑可用環境變數 ELENS_MODEL_PATH 指定；Tesseract 依 TESSERACT_CMD、PATH 尋找。"""
    path = model_path or Path(os.environ.get("ELENS_MODEL_PATH", DEFAULT_MODEL_PATH))

    def load_crnn() -> ImageRecognizer:
        if not path.is_file():
            raise EngineUnavailableError(f"找不到模型檔 {path}")
        # 用查字的同一份字典當單字表修正辨識結果（黏字、錯一個字母）；字典還沒建就只用貪婪解碼
        lexicon = load_lexicon(DEFAULT_DICTIONARY) if DEFAULT_DICTIONARY.is_file() else None
        return _serialized(crnn_image_recognizer(path, lexicon=lexicon))

    def load_tesseract() -> ImageRecognizer:
        executable = find_tesseract()
        if executable is None:
            raise EngineUnavailableError("找不到 Tesseract，請安裝或設定 TESSERACT_CMD")
        return _with_pipe_as_i(tesseract_image_recognizer(executable))

    return Engines({"crnn": load_crnn, "tesseract": load_tesseract})
