"""在同一批文字行圖片上比較「我的 CRNN」和 Tesseract：CER、WER、每行花多少時間。"""

from __future__ import annotations

import csv
import os
import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from elens_ml.charset import normalize
from elens_ml.metrics import character_error_rate, greedy_decode, word_error_rate
from elens_ml.synth.dataset import LABELS_FILE, read_labels

# 一次辨識一批圖片，回傳每張的文字
Recognizer = Callable[[Sequence[Path]], list[str]]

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


def tesseract_recognizer(executable: Path, scale: int = 2, border: int = 10) -> Recognizer:
    """Tesseract 單行模式（--psm 7）。

    Tesseract 對太小的字辨識較差，所以先放大 `scale` 倍、四周補白，給它公平的條件。
    """

    def recognize(paths: Sequence[Path]) -> list[str]:
        texts: list[str] = []
        with tempfile.TemporaryDirectory() as tmp:
            prepared = Path(tmp) / "line.png"
            for path in paths:
                with Image.open(path) as image:
                    gray = image.convert("L")
                    gray = gray.resize((gray.width * scale, gray.height * scale))
                    ImageOps.expand(gray, border=border, fill=255).save(prepared)
                result = subprocess.run(  # noqa: S603  執行檔路徑由本程式決定，不含使用者輸入
                    [str(executable), str(prepared), "stdout", "--psm", "7", "-l", "eng"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    check=True,
                )
                texts.append(normalize(result.stdout))
        return texts

    return recognize


def crnn_recognizer(model_path: Path, batch_size: int = 64) -> Recognizer:
    """載入訓練好的 CRNN；圖片用和訓練時相同的方式補白到固定寬度（太寬會壓窄）。"""
    import keras

    from elens_ml.data import IMAGE_HEIGHT, TRAIN_WIDTH, prepare_image

    model = keras.models.load_model(model_path, compile=False)

    def recognize(paths: Sequence[Path]) -> list[str]:
        batch = np.empty((len(paths), IMAGE_HEIGHT, TRAIN_WIDTH, 1), dtype=np.uint8)
        for i, path in enumerate(paths):
            with Image.open(path) as image:
                batch[i, :, :, 0] = prepare_image(image)
        logits = model.predict(batch, batch_size=batch_size, verbose=0)
        # 和 Tesseract 一樣整理空白，比較才公平
        return [" ".join(text.split()) for text in greedy_decode(np.asarray(logits))]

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
