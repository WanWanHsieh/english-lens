import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest
from PIL import Image

from elens_backend.engines import (
    Engines,
    EngineUnavailableError,
    auto_recognizer,
    default_engines,
    dictionary_word_ratio,
    prefer_tesseract,
)
from elens_backend.pipeline import TaggedText
from elens_ml.evaluate import ImageRecognizer
from elens_ml.lexicon import Lexicon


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


def _named(*names: str) -> list[Image.Image]:
    # 尺寸各不相同，才分得出是哪一張（PIL 圖片相等是比內容）
    return [Image.new("L", (4 + i, 4), 255) for i, _ in enumerate(names)]


LEXICON = Lexicon.from_words(["the", "cat", "sat", "on", "mat", "book"])


@pytest.mark.parametrize(
    ("crnn", "confidence", "tesseract", "expected"),
    [
        ("THE CAI SAT", 0.5, "THE CAT SAT", True),
        ("THE CAI SAT", 0.99, "THE CAT SAT", False),  # CRNN 有把握
        ("THE CAT SAT", 0.5, "THE CAT SAT", False),  # CRNN 本來就像英文
        ("THE CAI SAT", 0.5, "THE CAI SAT", False),  # Tesseract 也不像英文
        ("THE CAI SAT ON MAT", 0.5, "THE CAT", False),  # Tesseract 漏字
        ("THE CAI SAT", 0.5, "   ", False),
    ],
)
def test_prefer_tesseract(crnn: str, confidence: float, tesseract: str, expected: bool) -> None:
    assert prefer_tesseract(crnn, confidence, tesseract, LEXICON) is expected


def test_dictionary_word_ratio_ignores_punctuation_and_numbers() -> None:
    assert dictionary_word_ratio("The cat, 42 dgo!", LEXICON) == pytest.approx(2 / 3)
    assert dictionary_word_ratio("", LEXICON) == 0.0


def test_auto_asks_tesseract_only_about_unsure_lines() -> None:
    images = _named("a", "b", "c")
    sent: list[int] = []

    def crnn(batch: Sequence[Image.Image]) -> list[tuple[str, float]]:
        return [("THE CAT", 0.99), ("THE CAI", 0.5), ("ON MAI", 0.5)][: len(batch)]

    def tesseract(batch: Sequence[Image.Image]) -> list[str]:
        sent.extend(images.index(image) for image in batch)
        return ["THE CAT", "ON MAIS"][: len(batch)]

    result = auto_recognizer(crnn, tesseract, LEXICON)(images)
    assert sent == [1, 2]
    assert result == [
        TaggedText("THE CAT", "crnn"),
        TaggedText("THE CAT", "tesseract"),
        TaggedText("ON MAI", "crnn"),  # Tesseract 也不像英文：保留 CRNN
    ]


@pytest.mark.parametrize(("text", "confidence"), [("ok", 0.99), ("THE CAT SAT", 0.5)])
def test_auto_skips_tesseract_when_crnn_is_fine(text: str, confidence: float) -> None:
    def tesseract(batch: Sequence[Image.Image]) -> list[str]:
        raise AssertionError("不該呼叫 Tesseract")

    crnn = lambda batch: [(text, confidence)] * len(batch)  # noqa: E731
    assert auto_recognizer(crnn, tesseract, LEXICON)(_named("a")) == [TaggedText(text, "crnn")]


def test_auto_keeps_crnn_when_tesseract_fails() -> None:
    def tesseract(batch: Sequence[Image.Image]) -> list[str]:
        raise subprocess.TimeoutExpired("tesseract", 30)

    crnn = lambda batch: [("THE CAI", 0.5)] * len(batch)  # noqa: E731
    result = auto_recognizer(crnn, tesseract, LEXICON)(_named("a"))
    assert result == [TaggedText("THE CAI", "crnn")]
