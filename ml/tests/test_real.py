from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

from elens_ml.evaluate import find_tesseract
from elens_ml.real import (
    REVIEW_FILE,
    DetectedLine,
    crop_line,
    extract_lines,
    parse_tesseract_tsv,
    write_review_page,
)
from elens_ml.synth.dataset import LABELS_FILE, read_labels

HEADER = (
    "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext"
)


def _row(level: int, line: int, word: int, box: tuple[int, int, int, int], text: str = "") -> str:
    left, top, width, height = box
    conf = "-1" if level < 5 else "95"
    return f"{level}\t1\t1\t1\t{line}\t{word}\t{left}\t{top}\t{width}\t{height}\t{conf}\t{text}"


def test_parse_groups_words_into_lines_and_skips_noise() -> None:
    tsv = "\n".join(
        [
            HEADER,
            _row(4, 1, 0, (10, 20, 300, 30)),
            _row(5, 1, 1, (10, 20, 80, 30), "Hello,"),
            _row(5, 1, 2, (100, 20, 90, 30), "\u201cworld\u201d"),
            _row(4, 2, 0, (10, 60, 300, 30)),  # 沒有任何字的空行
            _row(4, 3, 0, (10, 100, 50, 4)),
            _row(5, 3, 1, (10, 100, 50, 4), "-"),  # 太矮，是雜點
        ]
    )
    assert parse_tesseract_tsv(tsv) == [DetectedLine(10, 20, 300, 30, 'Hello, "world"')]


def test_crop_line_adds_padding_but_stays_inside_page() -> None:
    page = Image.new("L", (200, 100), 255)
    crop = crop_line(page, DetectedLine(left=0, top=10, width=150, height=20, text="x"))
    assert crop.size == (154, 28)  # 左邊貼齊頁面邊界，其他三邊各多 4 像素


def test_review_page_escapes_html(tmp_path: Path) -> None:
    path = write_review_page(tmp_path, [("a.png", '<b> & "quote"', "p.jpg")])
    page = path.read_text(encoding="utf-8")
    assert "&lt;b&gt; &amp; &quot;quote&quot;" in page
    assert "<b> &" not in page


def _make_page(path: Path, lines: list[str]) -> None:
    font = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", 40)
    page = Image.new("RGB", (1400, 120 + 80 * len(lines)), "white")
    draw = ImageDraw.Draw(page)
    for i, text in enumerate(lines):
        draw.text((60, 60 + 80 * i), text, font=font, fill="black")
    page.save(path, quality=90)


def test_extract_lines_end_to_end(tmp_path: Path) -> None:
    executable = find_tesseract()
    if executable is None or not Path(r"C:\Windows\Fonts\arial.ttf").is_file():
        pytest.skip("需要 Tesseract 和 Arial 字型")
    lines = [
        "The meeting has been moved to Friday.",
        "Please submit the report by 5:30 p.m.",
        'She said, "The budget is $1,200."',
    ]
    (tmp_path / "raw").mkdir()
    _make_page(tmp_path / "raw" / "page1.jpg", lines)
    (tmp_path / "raw" / "notes.txt").write_text("不是照片，要略過", encoding="utf-8")

    count = extract_lines(tmp_path / "raw", tmp_path / "lines", executable)

    assert count == 3
    rows = read_labels(tmp_path / "lines" / LABELS_FILE)
    assert [text for _, text in rows] == lines
    assert all((tmp_path / "lines" / name).is_file() for name, _ in rows)
    assert (tmp_path / "lines" / REVIEW_FILE).is_file()


def test_extract_lines_requires_photos(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="沒有 JPG"):
        extract_lines(tmp_path, tmp_path / "out", Path("tesseract"))


def test_extract_lines_keeps_reviewed_labels(tmp_path: Path) -> None:
    out = tmp_path / "lines"
    out.mkdir()
    (out / LABELS_FILE).write_text("file\ttext\tsource\na.png\t校對過\tp.jpg\n", encoding="utf-8")
    with pytest.raises(FileExistsError, match="--force"):
        extract_lines(tmp_path, out, Path("tesseract"))
    assert "校對過" in (out / LABELS_FILE).read_text(encoding="utf-8")


def test_review_page_text_containing_placeholder_is_left_alone(tmp_path: Path) -> None:
    page = write_review_page(tmp_path, [("a.png", "__HEADER__", "p.jpg")]).read_text("utf-8")
    assert 'value="__HEADER__"' in page
