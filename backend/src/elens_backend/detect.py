"""文字偵測：用深度學習模型（DBNet）找出照片中哪些地方是文字。

模型是 PaddleOCR 的 PP-OCRv3 英文偵測模型（DBNet 架構，OpenCV Model Zoo 轉成的 ONNX，
Apache 2.0），用 OpenCV DNN 執行，不用另外裝套件。偵測結果只當「遮罩」：遮罩外的筆畫
（插圖、色塊邊緣、橫線、背面透字）在切行時忽略，合併成行、分欄、切圖仍由 `segment` 負責。

模型檔不進 git；路徑用環境變數 ELENS_DETECT_MODEL 指定（預設見 DEFAULT_DETECT_MODEL），
ELENS_DETECT=0 可關掉偵測。找不到模型檔時自動改回規則式切行，不影響辨識。
"""

from __future__ import annotations

import logging
import os
import threading
from collections.abc import Callable
from pathlib import Path

import cv2
import numpy as np
import numpy.typing as npt

logger = logging.getLogger(__name__)

DEFAULT_DETECT_MODEL = Path("models/ppocrv3-det/text_detection_en_ppocrv3_2023may.onnx")
_MAX_SIDE = 1280  # 長邊縮到這麼大再偵測：太小會漏掉小字，太大 CPU 跑太久
_STRIDE = 32  # DBNet 的輸入寬高要是 32 的倍數
_MEAN = (123.675, 116.28, 103.53)  # ImageNet 平均值與標準差（PP-OCR 訓練時的正規化）
_STD = (0.229, 0.224, 0.225)
_BINARY_THRESHOLD = 0.3
_POLYGON_THRESHOLD = 0.5
_MAX_CANDIDATES = 1000  # 整頁小字可能有上百行，比 Model Zoo 範例的 200 多
_UNCLIP_RATIO = 2.0  # 偵測框往外擴：DBNet 預測的是縮小過的文字核心

TextMasker = Callable[[npt.NDArray[np.uint8]], npt.NDArray[np.bool_] | None]
"""輸入灰階圖，回傳同大小的文字遮罩；沒偵測到任何文字時回傳 None（改用規則式切行）。"""


def _input_size(height: int, width: int) -> tuple[int, int]:
    """保持長寬比、長邊不超過 _MAX_SIDE、寬高都是 32 的倍數。回傳 (寬, 高)。"""
    scale = min(1.0, _MAX_SIDE / max(height, width))
    w = max(_STRIDE, round(width * scale / _STRIDE) * _STRIDE)
    h = max(_STRIDE, round(height * scale / _STRIDE) * _STRIDE)
    return w, h


class TextDetector:
    """包裝 cv2.dnn_TextDetectionModel_DB。

    第一次使用才載入；同一時間只跑一個（DNN 模型不保證執行緒安全）。
    """

    def __init__(self, model_path: Path) -> None:
        self._path = model_path
        self._model: cv2.dnn.TextDetectionModel_DB | None = None
        self._broken = False  # 模型檔壞掉（例如下載到 LFS 指標檔）時不再重試
        self._lock = threading.Lock()

    def _load(self) -> cv2.dnn.TextDetectionModel_DB:
        model = cv2.dnn.TextDetectionModel_DB(cv2.dnn.readNet(str(self._path)))
        model.setBinaryThreshold(_BINARY_THRESHOLD)
        model.setPolygonThreshold(_POLYGON_THRESHOLD)
        model.setMaxCandidates(_MAX_CANDIDATES)
        model.setUnclipRatio(_UNCLIP_RATIO)
        model.setInputMean(_MEAN)
        model.setInputScale(tuple(1.0 / 255.0 / s for s in _STD))
        return model

    def detect(self, gray: npt.NDArray[np.uint8]) -> list[npt.NDArray[np.int32]]:
        """回傳每個文字區塊的四個角（原圖座標）。"""
        height, width = gray.shape[:2]
        size = _input_size(height, width)
        resized = cv2.resize(gray, size, interpolation=cv2.INTER_AREA)
        bgr = cv2.cvtColor(resized, cv2.COLOR_GRAY2BGR)
        scale = np.array([width / size[0], height / size[1]], dtype=np.float64)
        with self._lock:
            if self._model is None:
                try:
                    self._model = self._load()
                except cv2.error:
                    self._broken = True  # 載入就失敗：模型檔壞了（例如 LFS 指標檔），之後不再重試
                    raise
            self._model.setInputSize(size)
            quads, _ = self._model.detect(bgr)
        return [np.round(np.asarray(q, dtype=np.float64) * scale).astype(np.int32) for q in quads]

    def __call__(self, gray: npt.NDArray[np.uint8]) -> npt.NDArray[np.bool_] | None:
        if self._broken:
            return None
        try:
            quads = self.detect(gray)
        except cv2.error:
            # 偵測只是輔助：失敗時改用規則式切行，不讓整個辨識（連 Tesseract）都回 500
            logger.exception("文字偵測失敗（%s），改用規則式切行", self._path)
            return None
        if not quads:
            return None
        mask = np.zeros(gray.shape[:2], dtype=np.uint8)
        for quad in quads:  # 一次畫多個時重疊處會互相抵銷（奇偶填色），所以一個一個畫
            cv2.fillPoly(mask, [quad], 1)
        return mask.astype(bool)


def default_masker(model_path: Path | None = None) -> TextMasker | None:
    """有模型檔就回傳偵測器；關掉或找不到模型時回傳 None（用規則式切行）。"""
    if os.environ.get("ELENS_DETECT", "1") == "0":
        logger.info("文字偵測已關閉（ELENS_DETECT=0），使用規則式切行")
        return None
    path = model_path or Path(os.environ.get("ELENS_DETECT_MODEL", DEFAULT_DETECT_MODEL))
    if not path.is_file():
        logger.warning("找不到文字偵測模型 %s，使用規則式切行", path)
        return None
    return TextDetector(path)
