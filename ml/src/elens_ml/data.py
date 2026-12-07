"""把文字行資料夾（合成資料或真實照片）讀成訓練用的 numpy 陣列。"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import numpy.typing as npt
from PIL import Image

from elens_ml.charset import encode
from elens_ml.synth.dataset import LABELS_FILE, read_labels

IMAGE_HEIGHT = 32
TRAIN_WIDTH = 512  # 合成資料約 99% 的圖寬度在這以內；更寬的會被壓窄
PAD_VALUE = 255  # 右邊補白，和紙張一樣


@dataclass(frozen=True)
class LineDataset:
    """images: (N, 32, 512, 1) uint8；labels: (N, max_len) int32，用 0（blank）補齊。"""

    images: npt.NDArray[np.uint8]
    labels: npt.NDArray[np.int32]
    texts: list[str]


def prepare_image(image: Image.Image, width: int = TRAIN_WIDTH) -> npt.NDArray[np.uint8]:
    """灰階、縮成高 32；太寬就壓窄，不夠寬就在右邊補白。回傳 (32, width)。"""
    gray = image.convert("L")
    new_width = max(1, round(gray.width * IMAGE_HEIGHT / gray.height))
    gray = gray.resize((min(new_width, width), IMAGE_HEIGHT), Image.Resampling.BILINEAR)
    canvas = np.full((IMAGE_HEIGHT, width), PAD_VALUE, dtype=np.uint8)
    canvas[:, : gray.width] = np.asarray(gray, dtype=np.uint8)
    return canvas


def load_dataset(directory: Path, width: int = TRAIN_WIDTH) -> LineDataset:
    rows = read_labels(directory / LABELS_FILE)
    if not rows:
        raise ValueError(f"{directory} 沒有任何樣本")
    images = np.empty((len(rows), IMAGE_HEIGHT, width, 1), dtype=np.uint8)
    encoded: list[list[int]] = []
    for i, (name, text) in enumerate(rows):
        with Image.open(directory / name) as image:
            images[i, :, :, 0] = prepare_image(image, width)
        encoded.append(encode(text))

    labels = np.zeros((len(rows), max(len(e) for e in encoded)), dtype=np.int32)
    for i, indices in enumerate(encoded):
        labels[i, : len(indices)] = indices
    return LineDataset(images=images, labels=labels, texts=[text for _, text in rows])


def load_datasets(directories: Sequence[Path], width: int = TRAIN_WIDTH) -> LineDataset:
    """讀多個資料夾並接在一起；labels 補齊到最長的那一份。"""
    if not directories:
        raise ValueError("至少要一個資料夾")
    parts = [load_dataset(directory, width) for directory in directories]
    max_len = max(part.labels.shape[1] for part in parts)
    labels = np.concatenate(
        [np.pad(part.labels, ((0, 0), (0, max_len - part.labels.shape[1]))) for part in parts]
    )
    return LineDataset(
        images=np.concatenate([part.images for part in parts]),
        labels=labels.astype(np.int32),
        texts=[text for part in parts for text in part.texts],
    )
