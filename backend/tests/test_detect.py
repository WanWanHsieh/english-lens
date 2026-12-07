from pathlib import Path

import numpy as np
import pytest

from elens_backend import detect
from elens_backend.detect import TextDetector, default_masker


def test_input_size_keeps_aspect_and_multiple_of_32() -> None:
    assert detect._input_size(1478, 1108) == (960, 1280)
    assert detect._input_size(100, 50) == (64, 96)
    w, h = detect._input_size(4000, 3000)
    assert max(w, h) <= 1280 + 16 and w % 32 == 0 and h % 32 == 0


def test_default_masker_is_none_when_disabled_or_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    model = tmp_path / "det.onnx"
    model.write_bytes(b"x")
    monkeypatch.setenv("ELENS_DETECT", "0")
    assert default_masker(model) is None
    monkeypatch.setenv("ELENS_DETECT", "1")
    assert default_masker(tmp_path / "missing.onnx") is None
    assert isinstance(default_masker(model), TextDetector)


class _FakeModel:
    def __init__(self, quads: list[list[list[int]]]) -> None:
        self.quads = quads
        self.sizes: list[tuple[int, int]] = []

    def setInputSize(self, size: tuple[int, int]) -> None:  # noqa: N802  # OpenCV 的方法名稱
        self.sizes.append(size)

    def detect(self, image: np.ndarray) -> tuple[list[list[list[int]]], list[float]]:
        assert image.shape == (self.sizes[-1][1], self.sizes[-1][0], 3)
        return self.quads, [1.0] * len(self.quads)


def test_detector_scales_quads_back_to_original_size(monkeypatch: pytest.MonkeyPatch) -> None:
    # 原圖 2560x640 → 輸入 1280x320（縮一半）；模型在 (10,20)-(110,60) 找到一塊字
    fake = _FakeModel([[[10, 60], [10, 20], [110, 20], [110, 60]]])
    detector = TextDetector(Path("unused.onnx"))
    monkeypatch.setattr(detector, "_load", lambda: fake)
    mask = detector(np.full((640, 2560), 255, dtype=np.uint8))
    assert fake.sizes == [(1280, 320)]
    assert mask is not None and mask.shape == (640, 2560)
    ys, xs = np.nonzero(mask)
    assert (xs.min(), ys.min(), xs.max(), ys.max()) == (20, 40, 220, 120)


def test_detector_returns_none_when_nothing_found(monkeypatch: pytest.MonkeyPatch) -> None:
    detector = TextDetector(Path("unused.onnx"))
    monkeypatch.setattr(detector, "_load", lambda: _FakeModel([]))
    assert detector(np.full((100, 100), 255, dtype=np.uint8)) is None


def test_overlapping_quads_do_not_cancel_out(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _FakeModel(
        [[[0, 0], [60, 0], [60, 40], [0, 40]], [[0, 20], [60, 20], [60, 60], [0, 60]]]
    )
    detector = TextDetector(Path("unused.onnx"))
    monkeypatch.setattr(detector, "_load", lambda: fake)
    mask = detector(np.full((64, 64), 255, dtype=np.uint8))
    assert mask is not None and mask[30, 30]  # 兩塊重疊的地方仍然是文字


def test_broken_model_falls_back_without_retrying(tmp_path: Path) -> None:
    # 下載到 Git LFS 指標檔之類的壞檔：不能讓辨識回 500，改用規則式切行，而且之後不再重試
    model = tmp_path / "det.onnx"
    model.write_text("version https://git-lfs.github.com/spec/v1\n", encoding="utf-8")
    detector = TextDetector(model)
    gray = np.full((64, 64), 255, dtype=np.uint8)
    assert detector(gray) is None
    assert detector._broken
    assert detector(gray) is None
