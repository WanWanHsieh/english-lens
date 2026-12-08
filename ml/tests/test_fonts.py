from pathlib import Path

import pytest

from elens_ml.synth.fonts import FONT_SETS, HANDWRITTEN_FONT_FILES, find_fonts


def test_find_fonts_uses_given_names(tmp_path: Path) -> None:
    (tmp_path / "comic.ttf").write_bytes(b"")
    (tmp_path / "arial.ttf").write_bytes(b"")
    assert find_fonts(tmp_path, HANDWRITTEN_FONT_FILES) == [tmp_path / "comic.ttf"]


def test_find_fonts_errors_when_none_found(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        find_fonts(tmp_path, HANDWRITTEN_FONT_FILES)


def test_font_sets_do_not_overlap() -> None:
    assert set(FONT_SETS) == {"print", "handwritten"}
    assert not set(FONT_SETS["print"]) & set(FONT_SETS["handwritten"])
