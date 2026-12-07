from collections.abc import Callable, Sequence

import numpy as np
import numpy.typing as npt
import pytest
from PIL import Image, ImageDraw, ImageFont

from elens_backend import segment as segment_module
from elens_backend.segment import (
    LineBox,
    PageTooComplexError,
    find_lines,
    light_text_regions,
    main_column,
    segment,
    split_columns,
)

PageMaker = Callable[[Sequence[Sequence[str]]], Image.Image]  # 見 conftest.make_page


def _gray(image: Image.Image) -> npt.NDArray[np.uint8]:
    return np.asarray(image.convert("L"), dtype=np.uint8)


def test_find_lines_returns_each_text_line_top_to_bottom(make_page: PageMaker) -> None:
    page = make_page([["The first line of text", "a second, longer line here"], ["New paragraph"]])
    boxes = find_lines(_gray(page))
    assert len(boxes) == 3
    assert [b.top for b in boxes] == sorted(b.top for b in boxes)
    assert all(55 <= b.left <= 70 for b in boxes)
    assert boxes[1].width > boxes[2].width


def test_find_lines_keeps_dots_and_commas_with_their_line(make_page: PageMaker) -> None:
    # i、j 的點與身體之間有空隙，逗號在基線下方，都不能被切成另一行
    boxes = find_lines(_gray(make_page([["mini jiji iii, yes.", "quiet joking, i think"]])))
    assert len(boxes) == 2


def test_find_lines_ignores_blank_page_and_specks() -> None:
    page = Image.new("L", (400, 300), 255)
    assert find_lines(_gray(page)) == []
    ImageDraw.Draw(page).rectangle((100, 100, 102, 102), fill=0)
    assert find_lines(_gray(page)) == []


def test_find_lines_tolerates_slight_skew(make_page: PageMaker) -> None:
    lines = [
        "A tilted photo still has",
        "four separate lines of",
        "text that should not merge",
        "into one big block.",
    ]
    page = make_page([lines]).rotate(2.5, expand=True, fillcolor=255)
    assert len(find_lines(_gray(page))) == 4


def test_main_column_drops_side_notes() -> None:
    # 左對齊的內文、一個置中標題、右邊一欄窄的註解
    body = [LineBox(100, 100 + 40 * i, 500, 28) for i in range(8)]
    title = LineBox(250, 65, 200, 30)
    notes = [LineBox(700, 100 + 40 * i, 60, 28) for i in range(8)]
    boxes = [title, *body, *notes]
    assert main_column(boxes, char_height=20) == list(range(9))


def test_segment_keeps_only_main_column() -> None:
    font = ImageFont.load_default(size=28)
    page = Image.new("L", (1100, 500), 255)
    draw = ImageDraw.Draw(page)
    for i in range(6):
        draw.text((60, 40 + 60 * i), "the main body text goes here", fill=0, font=font)
        draw.text((900, 40 + 60 * i), "note", fill=0, font=font)
    boxes = segment(_gray(page)).boxes
    assert len(boxes) == 6
    assert all(box.right < 800 for box in boxes)
    assert len(segment(_gray(page), main_column_only=False).boxes) == 12


def test_crop_whitens_strokes_of_other_lines() -> None:
    # 兩行靠得很近：第一行切圖的留邊範圍裡會含到第二行的上半部，那些筆畫要被塗白
    font = ImageFont.load_default(size=28)
    page = Image.new("L", (600, 120), 255)
    draw = ImageDraw.Draw(page)
    draw.text((20, 20), "Each line holds the text", fill=0, font=font)  # 沒有下伸筆畫
    draw.text((20, 43), "lllll kkkkk hhhh", fill=0, font=font)  # 上伸筆畫伸進上一行的留邊
    result = segment(_gray(page))
    assert len(result.boxes) == 2
    first = result.boxes[0]
    pad = max(2, round(first.height * 0.2))
    left, top = max(0, first.left - pad), max(0, first.top - pad)
    right, bottom = first.right + pad, first.bottom + pad
    original = _gray(page)[top:bottom, left:right]
    region_owner = result.owner[result.labels[top:bottom, left:right]]
    from_second_line = (result.labels[top:bottom, left:right] != 0) & (region_owner == 1)
    assert from_second_line.any(), "前提：留邊範圍內要真的有第二行的筆畫"
    assert original[from_second_line].min() < 128
    crop = np.asarray(result.crop(page, 0))
    assert crop[from_second_line].min() == 255


def test_segment_rejects_pages_with_too_many_strokes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(segment_module, "_MAX_COMPONENTS", 10)
    page = Image.new("L", (400, 400), 255)
    draw = ImageDraw.Draw(page)
    for x in range(20, 380, 20):
        draw.rectangle((x, 50, x + 8, 58), fill=0)
    with pytest.raises(PageTooComplexError):
        segment(_gray(page))


def test_crop_adds_padding_within_bounds(make_page: PageMaker) -> None:
    page = make_page([["Padding check"]])
    result = segment(_gray(page))
    box = result.boxes[0]
    pad = max(2, round(box.height * 0.2))
    assert result.crop(page, 0).size == (box.width + 2 * pad, box.height + 2 * pad)


def test_split_columns_orders_left_page_before_right_page() -> None:
    left = [LineBox(50, 100 + 40 * i, 300, 28) for i in range(3)]
    right = [LineBox(500, 60 + 40 * i, 300, 28) for i in range(3)]
    title = LineBox(120, 40, 150, 30)  # 置中的標題和下面的內文重疊，算同一欄
    boxes = [right[0], left[0], right[1], title, left[1], right[2], left[2]]
    columns = split_columns(boxes)
    assert [[boxes[i] for i in column] for column in columns] == [[title, *left], right]


def test_segment_all_columns_reads_one_column_after_another() -> None:
    font = ImageFont.load_default(size=28)
    page = Image.new("L", (1200, 500), 255)
    draw = ImageDraw.Draw(page)
    for i in range(5):
        draw.text((60, 40 + 60 * i), "left page body text here", fill=0, font=font)
        draw.text((700, 70 + 60 * i), "right page body text", fill=0, font=font)
    found = segment(_gray(page), main_column_only=False)
    assert len(found.boxes) == 10
    assert all(box.right < 600 for box in found.boxes[:5])
    assert all(box.left > 600 for box in found.boxes[5:])
    assert found.columns == [0] * 5 + [1] * 5


def test_text_mask_drops_strokes_outside_detected_text() -> None:
    # 文字左邊有一張「插圖」（實心圓），每行底下有一條橫線緊貼著字：沒有遮罩時會干擾切行
    font = ImageFont.load_default(size=28)
    page = Image.new("L", (900, 400), 255)
    draw = ImageDraw.Draw(page)
    mask = np.zeros((400, 900), dtype=bool)
    for i in range(4):
        y = 40 + 80 * i
        draw.ellipse((20, y - 10, 90, y + 50), fill=0)
        draw.text((150, y), "Want to take some pictures?", fill=0, font=font)
        draw.line((120, y + 38, 880, y + 42), fill=0, width=2)
        mask[y - 4 : y + 34, 140:600] = True
    found = segment(_gray(page), text_mask=mask)
    boxes = found.boxes
    assert len(boxes) == 4
    assert all(box.left >= 140 and box.right <= 600 for box in boxes)
    assert all(box.bottom <= 40 + 80 * i + 34 for i, box in enumerate(boxes))
    # 切圖的留邊會碰到底下的橫線（遮罩外）：要塗白，不能進到辨識模型
    first = boxes[0]
    pad = max(2, round(first.height * 0.2))
    assert first.bottom + pad > 40 + 38, "前提：留邊範圍要碰到橫線"
    crop = np.asarray(found.crop(page, 0))
    assert crop[-pad:, :].min() == 255


def test_white_text_on_dark_bar_is_flipped_and_kept() -> None:
    # 黑底白字的標題（威利書頁的 CHECKLIST），離下面的內文比較遠；內文是一般白底黑字
    font = ImageFont.load_default(size=28)
    page = Image.new("L", (900, 520), 255)
    draw = ImageDraw.Draw(page)
    draw.rectangle((40, 20, 860, 80), fill=20)
    draw.text((330, 32), "CHECKLIST", fill=240, font=font)
    mask = np.zeros((520, 900), dtype=bool)
    mask[26:74, 300:520] = True
    for i in range(4):
        y = 100 + 45 * i
        draw.text((60, y), "A yellow Woof and friends went to the zoo", fill=0, font=font)
        mask[y - 4 : y + 34, 50:720] = True
    gray = _gray(page)
    flipped = light_text_regions(gray, mask)
    assert flipped[30:70, 310:510].all() and not flipped[90:].any()
    found = segment(gray, text_mask=mask)
    assert len(found.boxes) == 5
    title = found.boxes[0]
    assert title.left >= 300 and title.bottom <= 74
    crop = np.asarray(found.crop(page, 0))
    assert np.mean(crop) > 128  # 切給辨識模型的圖也反白成淺底深字
    # 沒有文字偵測時不反白（規則式切行維持原樣）
    assert segment(gray).flipped is None


def test_bold_dark_text_in_a_tight_box_is_not_flipped() -> None:
    # 白底黑字的粗體大字、偵測框很緊：墨水比例高，但仍是少數，不該被當成黑底白字
    font = ImageFont.load_default(size=48)
    page = Image.new("L", (600, 120), 255)
    draw = ImageDraw.Draw(page)
    draw.text((20, 30), "WOW HEAD", fill=0, font=font, stroke_width=2, stroke_fill=0)
    mask = np.zeros((120, 600), dtype=bool)
    mask[28:84, 18:290] = True
    assert not light_text_regions(_gray(page), mask).any()
