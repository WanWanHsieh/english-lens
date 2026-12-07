from collections.abc import Sequence
from pathlib import Path

import pytest
from PIL import Image

from elens_backend.engines import Engines, EngineUnavailableError, default_engines
from elens_ml.evaluate import ImageRecognizer


def _blank(images: Sequence[Image.Image]) -> list[str]:
    return [""] * len(images)


def test_engines_load_once_and_reuse() -> None:
    calls: list[str] = []

    def factory() -> ImageRecognizer:
        calls.append("load")
        return _blank

    engines = Engines({"fake": factory})
    first = engines.get("fake")
    assert engines.get("fake") is first
    assert calls == ["load"]


def test_unknown_engine_is_unavailable() -> None:
    with pytest.raises(EngineUnavailableError):
        Engines({}).get("nope")


def test_missing_model_file_is_unavailable(tmp_path: Path) -> None:
    engines = default_engines(model_path=tmp_path / "missing.keras")
    with pytest.raises(EngineUnavailableError, match="模型檔"):
        engines.get("crnn")


def test_failed_load_can_be_retried() -> None:
    attempts: list[int] = []

    def flaky() -> ImageRecognizer:
        attempts.append(1)
        if len(attempts) == 1:
            raise EngineUnavailableError("first try fails")
        return _blank

    engines = Engines({"flaky": flaky})
    with pytest.raises(EngineUnavailableError):
        engines.get("flaky")
    assert engines.get("flaky") is _blank


def test_tesseract_pipe_alone_becomes_i() -> None:
    from elens_backend.engines import _with_pipe_as_i

    def fake(images: Sequence[Image.Image]) -> list[str]:
        return ["| want to see it!", "a|b stays", ""]

    assert _with_pipe_as_i(fake)([]) == ["I want to see it!", "a|b stays", ""]
