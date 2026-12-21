import io
from collections.abc import Callable, Sequence

import numpy as np
import numpy.typing as npt
import pytest
from PIL import Image, ImageDraw, ImageFont

from elens_backend import pipeline
from elens_backend.pipeline import (
    ImageTooLargeError,
    InvalidImageError,
    InvalidRegionError,
    load_page,
    recognize_page,
)
from elens_backend.segment import LineBox

PageMaker = Callable[[Sequence[Sequence[str]]], Image.Image]  # 見 conftest.make_page


def _png(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_recognize_page_joins_lines_into_paragraphs(make_page: PageMaker) -> None:
    page = make_page([["The manage-", "ment team met."], ["Next part."]])
    answers = ["The manage-", "ment team met.", "Next part."]

    def fake(images: Sequence[Image.Image]) -> list[str]:
        assert len(images) == 3
        assert all(image.mode == "L" for image in images)
        return answers

    result = recognize_page(page, fake)
    assert result.paragraphs == ["The management team met.", "Next part."]
    assert result.text == "The management team met.\n\nNext part."
    assert [line.paragraph for line in result.lines] == [0, 0, 1]
    assert [line.text for line in result.lines] == answers


def test_line_breaks_keeps_each_book_line_as_its_own_paragraph(make_page: PageMaker) -> None:
    # 行距都一樣的對話頁：預設會併成一段，依原書斷行時每行一段（連字號也不接回）
    page = make_page([["Want to take some pictures?", "The camera is on.", "Come on! Smile-"]])
    answers = ["Want to take some pictures?", "The camera is on.", "Come on! Smile-"]
    result = recognize_page(page, lambda images: answers, line_breaks=True)
    assert result.paragraphs == answers
    assert [line.paragraph for line in result.lines] == [0, 1, 2]
    assert len(recognize_page(page, lambda images: answers).paragraphs) == 1


def test_recognize_page_splits_list_items_unless_line_breaks_is_on(make_page: PageMaker) -> None:
    # 清單：第一項比第二項短很多、沒有句尾標點、下一項大寫開頭 → 預設也拆成兩段
    page = make_page([["A row", "A person wearing a red tie"]])
    answers = ["A row", "A person wearing a red tie"]
    assert recognize_page(page, lambda images: answers).paragraphs == answers
    result = recognize_page(page, lambda images: answers, line_breaks=True)
    assert result.paragraphs == answers
    assert [line.paragraph for line in result.lines] == [0, 1]


def test_keep_drops_lines_that_are_not_english(make_page: PageMaker) -> None:
    # 圖示、中文被辨識成亂碼：整行拿掉，前後兩行仍接成同一段，並回報略過幾行
    page = make_page([["The manage-", "RD 7", "ment team met."], ["Next part."]])
    answers = ["The manage-", "RD 7", "ment team met.", "Next part."]
    result = recognize_page(page, lambda images: answers, keep=lambda text: text != "RD 7")
    assert result.paragraphs == ["The management team met.", "Next part."]
    assert [line.text for line in result.lines] == ["The manage-", "ment team met.", "Next part."]
    assert [line.paragraph for line in result.lines] == [0, 0, 1]
    assert result.skipped == 1
    assert recognize_page(page, lambda images: answers).skipped == 0


def test_keep_never_drops_the_second_half_of_a_hyphenated_word(make_page: PageMaker) -> None:
    page = make_page([["The informa-", "tion."]])
    answers = ["The informa-", "tion."]
    result = recognize_page(page, lambda images: answers, keep=lambda text: text != "tion.")
    assert result.paragraphs == ["The information."]
    assert result.skipped == 0


def test_recognize_page_with_no_text_skips_recognizer() -> None:
    def never(images: Sequence[Image.Image]) -> list[str]:
        raise AssertionError("沒有行就不該呼叫辨識")

    result = recognize_page(Image.new("L", (300, 200), 255), never)
    assert result.lines == []
    assert result.text == ""


def test_load_page_converts_to_grayscale() -> None:
    page = load_page(_png(Image.new("RGB", (30, 20), "red")))
    assert page.mode == "L"
    assert page.size == (30, 20)


def test_load_page_rejects_non_images() -> None:
    with pytest.raises(InvalidImageError):
        load_page(b"not an image")


def test_load_page_rejects_huge_images(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pipeline, "MAX_PIXELS", 100)
    with pytest.raises(ImageTooLargeError, match="太大"):
        load_page(_png(Image.new("L", (20, 20), 255)))


def test_load_page_rejects_formats_outside_allow_list() -> None:
    buffer = io.BytesIO()
    Image.new("L", (10, 10), 255).save(buffer, format="BMP")
    with pytest.raises(InvalidImageError):
        load_page(buffer.getvalue())


def test_load_page_applies_exif_rotation() -> None:
    # 手機直拍的照片：像素是橫的，EXIF 記錄要轉 90 度（Orientation = 6）
    image = Image.new("L", (40, 20), 255)
    exif = Image.Exif()
    exif[0x0112] = 6
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", exif=exif.tobytes())
    assert load_page(buffer.getvalue()).size == (20, 40)


def _two_columns() -> Image.Image:
    font = ImageFont.load_default(size=28)
    page = Image.new("L", (1200, 400), 255)
    draw = ImageDraw.Draw(page)
    for i in range(3):
        draw.text((60, 60 + 45 * i), "left side words", fill=0, font=font)
        draw.text((700, 60 + 45 * i), "right side words", fill=0, font=font)
    return page


def _numbered(images: Sequence[Image.Image]) -> list[str]:
    return [f"w{i}" for i in range(len(images))]


def test_all_columns_keeps_columns_as_separate_paragraphs() -> None:
    result = recognize_page(_two_columns(), _numbered, all_columns=True)
    assert result.paragraphs == ["w0 w1 w2", "w3 w4 w5"]
    assert all(line.box.left > 600 for line in result.lines[3:])


def test_line_breaks_numbers_lines_across_columns_and_regions() -> None:
    expected = [f"w{i}" for i in range(6)]
    result = recognize_page(_two_columns(), _numbered, all_columns=True, line_breaks=True)
    assert result.paragraphs == expected
    assert [line.paragraph for line in result.lines] == list(range(6))
    right, left = LineBox(650, 30, 500, 200), LineBox(20, 30, 500, 200)
    boxed = recognize_page(_two_columns(), _numbered, regions=[right, left], line_breaks=True)
    assert boxed.paragraphs == expected
    assert all(line.box.left > 600 for line in boxed.lines[:3])


def test_regions_are_read_in_the_given_order_with_page_coordinates() -> None:
    right = LineBox(650, 30, 500, 200)
    left = LineBox(20, 30, 500, 200)
    result = recognize_page(_two_columns(), _numbered, regions=[right, left])
    assert len(result.paragraphs) == 2
    assert all(line.box.left > 650 for line in result.lines[:3])
    assert all(line.box.right < 520 for line in result.lines[3:])
    assert [line.paragraph for line in result.lines] == [0, 0, 0, 1, 1, 1]


def test_regions_covering_the_page_many_times_are_rejected() -> None:
    whole = LineBox(0, 0, 1200, 400)
    with pytest.raises(InvalidRegionError, match="重疊太多"):
        recognize_page(_two_columns(), _numbered, regions=[whole, whole, whole])


def test_regions_outside_the_page_are_rejected() -> None:
    with pytest.raises(InvalidRegionError):
        recognize_page(_two_columns(), _numbered, regions=[LineBox(5000, 5000, 10, 10)])


def test_masker_runs_on_each_region_with_its_own_pixels() -> None:
    page = _two_columns()
    left = LineBox(0, 0, page.width // 2, page.height)
    right = LineBox(page.width // 2, 0, page.width - page.width // 2, page.height)
    shapes: list[tuple[int, ...]] = []

    def masker(gray: npt.NDArray[np.uint8]) -> npt.NDArray[np.bool_] | None:
        shapes.append(gray.shape)
        return None  # 沒偵測到 → 用規則式切行

    with_mask = recognize_page(page, _numbered, regions=[left, right], masker=masker)
    without = recognize_page(page, _numbered, regions=[left, right])
    assert shapes == [(left.height, left.width), (right.height, right.width)]
    assert [line.box for line in with_mask.lines] == [line.box for line in without.lines]
