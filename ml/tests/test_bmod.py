import io
import zipfile
from pathlib import Path

import pytest
from PIL import Image

from elens_ml.bmod import ZIP_NAME, build_set, read_list, sample_rows
from elens_ml.synth.dataset import LABELS_FILE, read_labels

LINES = {
    "a.jpg_rec_l0000.jpg": "The first line of a page.",
    "a.jpg_rec_l0001.jpg": "Second line with “curly quotes”.",
    "b.jpg_rec_l0000.jpg": "Greek α is not supported",
    "b.jpg_rec_l0001.jpg": "A much longer line that goes past the limit.",
    "c.jpg_rec_l0000.jpg": "The first line of a page.",  # 同一頁的另一張照片
}


def _fake_bmod(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(root / ZIP_NAME, "w") as archive:
        for name in LINES:
            buffer = io.BytesIO()
            Image.new("RGB", (120, 48), "white").save(buffer, format="JPEG")
            archive.writestr(f"lines/{name}", buffer.getvalue())
    (root / "valid.easy").write_text(
        "\n".join(f"{name} {text}" for name, text in LINES.items()) + "\n", encoding="utf-8"
    )
    return root


def test_read_list_normalizes_and_filters(tmp_path: Path) -> None:
    rows = read_list(_fake_bmod(tmp_path / "bmod") / "valid.easy", max_chars=40)
    texts = [text for _, text in rows]
    assert 'Second line with "curly quotes".' in texts  # 彎引號轉成直引號
    assert not any("Greek" in text for text in texts)  # 不支援的字元整行略過
    assert not any(len(text) > 40 for text in texts)


def test_sample_rows_excludes_texts_and_is_reproducible() -> None:
    rows = [(f"{i}.jpg", f"line {i}") for i in range(20)]
    first = sample_rows(rows, 5, seed=3, exclude={"line 0", "line 1"})
    assert first == sample_rows(rows, 5, seed=3, exclude={"line 0", "line 1"})
    assert not {"line 0", "line 1"} & {text for _, text in first}
    with pytest.raises(ValueError, match="count"):
        sample_rows(rows, 0, seed=3)


def test_build_set_extracts_images_and_skips_used_texts(tmp_path: Path) -> None:
    root = _fake_bmod(tmp_path / "bmod")
    eval_dir = tmp_path / "eval"
    build_set(root, "valid.easy", 1, eval_dir, seed=0, max_chars=30)
    used = {text for _, text in read_labels(eval_dir / LABELS_FILE)}

    count = build_set(root, "valid.easy", 10, tmp_path / "val", exclude_dirs=[eval_dir])
    rows = read_labels(tmp_path / "val" / LABELS_FILE)
    assert count == len(rows) > 0
    assert not used & {text for _, text in rows}
    for name, _ in rows:
        assert (tmp_path / "val" / name).is_file()
