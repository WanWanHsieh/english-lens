import io
from collections.abc import Callable, Sequence

import pytest
from PIL import Image

from elens_backend import pipeline
from elens_backend.pipeline import (
    ImageTooLargeError,
    InvalidImageError,
    load_page,
    recognize_page,
)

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
