"""在同一批文字行圖片上比較「我的 CRNN」和 Tesseract：CER、WER、每行花多少時間。"""

from __future__ import annotations

import csv
import io
import os
import shutil
import subprocess
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from elens_ml.charset import normalize
from elens_ml.lexicon import DEFAULT_BONUS, Lexicon, correct_line, log_softmax
from elens_ml.metrics import (
    character_error_rate,
    greedy_decode,
    line_confidence,
    word_error_rate,
)
from elens_ml.synth.dataset import LABELS_FILE, read_labels

# 一次辨識一批圖片，回傳每張的文字
Recognizer = Callable[[Sequence[Path]], list[str]]
# 同上，但輸入是已載入的圖片（後端整頁辨識用）
ImageRecognizer = Callable[[Sequence[Image.Image]], list[str]]
# 同上，另外附每行的信心分數（0～1，見 `metrics.line_confidence`）
ScoredRecognizer = Callable[[Sequence[Image.Image]], list[tuple[str, float]]]

_DEFAULT_TESSERACT = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")


@dataclass(frozen=True)
class EngineResult:
    name: str
    cer: float
    wer: float
    seconds_per_line: float
    predictions: list[str]


def find_tesseract() -> Path | None:
    """依序找環境變數 TESSERACT_CMD、PATH、Windows 預設安裝位置。"""
    candidates = [os.environ.get("TESSERACT_CMD"), shutil.which("tesseract")]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    return _DEFAULT_TESSERACT if _DEFAULT_TESSERACT.is_file() else None


def tesseract_image_recognizer(
    executable: Path, scale: int = 2, border: int = 10, timeout: float = 30.0
) -> ImageRecognizer:
    """Tesseract 單行模式（--psm 7），直接吃記憶體裡的圖片。

    Tesseract 對太小的字辨識較差，所以先放大 `scale` 倍、四周補白，給它公平的條件。
    """

    def recognize(images: Sequence[Image.Image]) -> list[str]:
        texts: list[str] = []
        for image in images:
            gray = image.convert("L")
            gray = gray.resize((gray.width * scale, gray.height * scale))
            buffer = io.BytesIO()
            ImageOps.expand(gray, border=border, fill=255).save(buffer, format="PNG")
            result = subprocess.run(  # noqa: S603  執行檔路徑由本程式決定，不含使用者輸入
                [str(executable), "stdin", "stdout", "--psm", "7", "-l", "eng"],
                input=buffer.getvalue(),
                capture_output=True,
                check=True,
                timeout=timeout,  # 單行正常不到一秒；卡住時不要一直佔著
            )
            texts.append(normalize(result.stdout.decode("utf-8")))
        return texts

    return recognize


def tesseract_recognizer(executable: Path, scale: int = 2, border: int = 10) -> Recognizer:
    """和 `tesseract_image_recognizer` 相同，但輸入是圖片路徑。"""
    return _from_paths(tesseract_image_recognizer(executable, scale, border))


def crnn_scored_recognizer(
    model_path: Path,
    batch_size: int = 64,
    lexicon: Lexicon | None = None,
    bonus: float = DEFAULT_BONUS,
) -> ScoredRecognizer:
    """載入訓練好的 CRNN；圖片用和訓練時相同的方式補白到固定寬度（太寬會壓窄）。

    給 `lexicon` 時，貪婪解碼後再用單字表修正不在表裡的字（見 `elens_ml.lexicon`）。
    信心分數取自貪婪解碼（單字表修正前），用來判斷這行要不要交給別的引擎。
    """
    import keras

    from elens_ml.data import IMAGE_HEIGHT, TRAIN_WIDTH, prepare_image

    model = keras.models.load_model(model_path, compile=False)

    def recognize(images: Sequence[Image.Image]) -> list[tuple[str, float]]:
        if not images:
            return []
        batch = np.empty((len(images), IMAGE_HEIGHT, TRAIN_WIDTH, 1), dtype=np.uint8)
        for i, image in enumerate(images):
            batch[i, :, :, 0] = prepare_image(image)
        logits = np.asarray(model.predict(batch, batch_size=batch_size, verbose=0))
        # 和 Tesseract 一樣整理空白，比較才公平
        texts = [" ".join(text.split()) for text in greedy_decode(logits)]
        if lexicon is not None:
            texts = [
                correct_line(text, log_softmax(line), lexicon, bonus)
                for text, line in zip(texts, logits, strict=True)
            ]
        return [(text, line_confidence(line)) for text, line in zip(texts, logits, strict=True)]

    return recognize


def crnn_image_recognizer(
    model_path: Path,
    batch_size: int = 64,
    lexicon: Lexicon | None = None,
    bonus: float = DEFAULT_BONUS,
) -> ImageRecognizer:
    """同 `crnn_scored_recognizer`，只回傳文字。"""
    scored = crnn_scored_recognizer(model_path, batch_size, lexicon, bonus)

    def recognize(images: Sequence[Image.Image]) -> list[str]:
        return [text for text, _ in scored(images)]

    return recognize


def crnn_recognizer(
    model_path: Path,
    batch_size: int = 64,
    lexicon: Lexicon | None = None,
    bonus: float = DEFAULT_BONUS,
) -> Recognizer:
    """和 `crnn_image_recognizer` 相同，但輸入是圖片路徑。"""
    return _from_paths(crnn_image_recognizer(model_path, batch_size, lexicon, bonus))


def _from_paths(recognize_images: ImageRecognizer) -> Recognizer:
    def recognize(paths: Sequence[Path]) -> list[str]:
        images: list[Image.Image] = []
        for path in paths:
            with Image.open(path) as image:
                images.append(image.copy())
        return recognize_images(images)

    return recognize


def evaluate_engine(
    name: str, recognizer: Recognizer, paths: Sequence[Path], references: Sequence[str]
) -> EngineResult:
    start = time.perf_counter()
    predictions = recognizer(paths)
    elapsed = time.perf_counter() - start
    return EngineResult(
        name=name,
        cer=character_error_rate(references, predictions),
        wer=word_error_rate(references, predictions),
        seconds_per_line=elapsed / len(paths),
        predictions=predictions,
    )


def load_lines(directory: Path, limit: int | None = None) -> tuple[list[Path], list[str]]:
    rows = read_labels(directory / LABELS_FILE)[:limit]
    if not rows:
        raise ValueError(f"{directory} 沒有任何樣本")
    return [directory / name for name, _ in rows], [text for _, text in rows]


def write_report(
    report_path: Path,
    paths: Sequence[Path],
    references: Sequence[str],
    results: Sequence[EngineResult],
) -> None:
    """逐行列出每個引擎的辨識結果，方便找出常見錯誤。"""
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("w", encoding="utf-8", newline="") as report:
        writer = csv.writer(report, delimiter="\t")
        writer.writerow(["file", "truth", *(result.name for result in results)])
        for i, (path, truth) in enumerate(zip(paths, references, strict=True)):
            writer.writerow([path.name, truth, *(result.predictions[i] for result in results)])
