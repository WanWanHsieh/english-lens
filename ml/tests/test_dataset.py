from pathlib import Path

import pytest
from PIL import Image

from elens_ml.cli import main
from elens_ml.synth.corpus import TextSampler
from elens_ml.synth.dataset import LABELS_FILE, generate, make_preview, read_labels

SAMPLER = TextSampler(['Quotes "inside", tabs never, commas, ok.', "Another short sentence here."])


def test_generate_writes_images_and_labels(tmp_path: Path, fonts: list[Path]) -> None:
    labels_path = generate(tmp_path, 12, fonts=fonts, sampler=SAMPLER, seed=3)
    rows = read_labels(labels_path)
    assert len(rows) == 12
    for name, text in rows:
        assert text
        with Image.open(tmp_path / name) as image:
            assert image.height == 32


def test_generate_is_reproducible(tmp_path: Path, fonts: list[Path]) -> None:
    first = read_labels(generate(tmp_path / "a", 5, fonts=fonts, sampler=SAMPLER, seed=9))
    second = read_labels(generate(tmp_path / "b", 5, fonts=fonts, sampler=SAMPLER, seed=9))
    assert first == second


def test_make_preview_stacks_images(tmp_path: Path, fonts: list[Path]) -> None:
    generate(tmp_path, 4, fonts=fonts, sampler=SAMPLER)
    with Image.open(make_preview(tmp_path, gap=2)) as preview:
        assert preview.height == 4 * 32 + 3 * 2


def test_generate_rejects_bad_arguments(tmp_path: Path, fonts: list[Path]) -> None:
    with pytest.raises(ValueError, match="count"):
        generate(tmp_path, 0, fonts=fonts, sampler=SAMPLER)
    with pytest.raises(ValueError, match="fonts"):
        generate(tmp_path, 1, fonts=[], sampler=SAMPLER)


def test_cli_synth(tmp_path: Path, fonts: list[Path]) -> None:
    main(["synth", "--out", str(tmp_path), "--count", "3", "--preview"])
    assert (tmp_path / LABELS_FILE).is_file()
    assert (tmp_path / "preview.png").is_file()
