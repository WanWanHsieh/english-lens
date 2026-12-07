from collections.abc import Sequence
from pathlib import Path

import pytest

from elens_ml.evaluate import (
    evaluate_engine,
    find_tesseract,
    load_lines,
    tesseract_recognizer,
    write_report,
)
from elens_ml.synth.corpus import TextSampler
from elens_ml.synth.dataset import generate
from elens_ml.synth.render import RenderConfig

SAMPLER = TextSampler(["Plain words make clean test lines for the engines."], max_len=24)


def test_evaluate_engine_scores_a_fake_recognizer(tmp_path: Path) -> None:
    paths = [tmp_path / "a.png", tmp_path / "b.png"]
    references = ["the cat", "on a mat"]

    def fake(batch: Sequence[Path]) -> list[str]:
        assert list(batch) == paths
        return ["the cat", "on a hat"]

    result = evaluate_engine("fake", fake, paths, references)
    assert result.cer == pytest.approx(1 / 15)
    assert result.wer == pytest.approx(1 / 5)
    assert result.predictions == ["the cat", "on a hat"]
    assert result.seconds_per_line >= 0


def test_load_lines_and_report(tmp_path: Path, fonts: list[Path]) -> None:
    generate(tmp_path / "data", 3, fonts=fonts, sampler=SAMPLER)
    paths, references = load_lines(tmp_path / "data", limit=2)
    assert len(paths) == len(references) == 2

    result = evaluate_engine("echo", lambda _: list(references), paths, references)
    report = tmp_path / "report.tsv"
    write_report(report, paths, references, [result])
    lines = report.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "file\ttruth\techo"
    assert len(lines) == 3


def test_load_lines_rejects_empty_folder(tmp_path: Path) -> None:
    (tmp_path / "labels.tsv").write_text("file\ttext\tfont\n", encoding="utf-8")
    with pytest.raises(ValueError, match="沒有任何樣本"):
        load_lines(tmp_path)


def test_tesseract_reads_clean_text(tmp_path: Path, fonts: list[Path]) -> None:
    executable = find_tesseract()
    if executable is None:
        pytest.skip("這台機器沒有安裝 Tesseract")
    arial = next((font for font in fonts if font.name.lower() == "arial.ttf"), fonts[0])
    generate(tmp_path, 2, fonts=[arial], sampler=SAMPLER, config=RenderConfig(augment=False))
    paths, references = load_lines(tmp_path)
    result = evaluate_engine("tesseract", tesseract_recognizer(executable), paths, references)
    assert result.cer < 0.1
