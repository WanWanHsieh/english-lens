import pytest

from elens_backend.paragraph import (
    build_paragraphs,
    group_paragraphs,
    join_hyphenated,
    split_list_items,
)
from elens_backend.segment import LineBox


@pytest.mark.parametrize(
    ("previous", "following", "expected"),
    [
        ("the manage-", "ment team", "the management team"),
        ("see page", "ten", "see page ten"),
        ("Hello -", "world", "Hello - world"),  # 連字號前不是字母：不是斷字
        ("pre-", "Order now", "pre- Order now"),  # 下一行大寫開頭：不接
        ("", "first", "first"),
        ("last", "", "last"),
    ],
)
def test_join_hyphenated(previous: str, following: str, expected: str) -> None:
    assert join_hyphenated(previous, following) == expected


def test_group_paragraphs_splits_on_large_gap() -> None:
    boxes = [LineBox(0, top, 100, 30) for top in (0, 40, 80, 170, 210)]
    assert group_paragraphs(boxes) == [0, 0, 0, 1, 1]


def test_group_paragraphs_handles_empty_and_single() -> None:
    assert group_paragraphs([]) == []
    assert group_paragraphs([LineBox(0, 0, 10, 10)]) == [0]


def test_build_paragraphs_joins_lines_and_skips_blank() -> None:
    texts = ["The quick  brown", "  ", "fox jum-", "ps over.", "New one."]
    assert build_paragraphs(texts, [0, 0, 0, 0, 1]) == (
        ["The quick brown fox jumps over.", "New one."],
        [0, 0, 0, 0, 1],
    )


def test_build_paragraphs_renumbers_after_empty_paragraph() -> None:
    # 中間那段（例如一個雜點自成一段）辨識不出文字：段號要和段落清單的索引對得上
    paragraphs, labels = build_paragraphs(["a", "", "b"], [0, 1, 2])
    assert paragraphs == ["a", "b"]
    assert labels == [0, -1, 1]


def _rows(*widths: int, left: int = 0) -> list[LineBox]:
    """一行行往下排的行框，行高 20，寬度依序給。"""
    return [LineBox(left, 30 * i, width, 20) for i, width in enumerate(widths)]


@pytest.mark.parametrize(
    ("texts", "widths", "expected"),
    [
        # 清單：第一行沒寫滿、沒有句尾標點，下一行大寫開頭 → 拆開
        (["A row in height order", "A person wearing a red tie"], [430, 525], [0, 1]),
        # 句子跨行：下一行小寫開頭 → 不拆
        (["We walked along the", "river bank today."], [430, 525], [0, 0]),
        # 前一行寫滿到右緣 → 不拆
        (["The meeting starts at", "Nine in the morning."], [520, 525], [0, 0]),
        # 前一行有句尾標點（參差不齊的內文、童書）→ 不拆
        (["The camera is on.", "Come on! Smile!"], [300, 525], [0, 0]),
        # 逗號、連字號結尾：句子還沒完 → 不拆
        (["Dear Ms. Chen,", "Thank you for your letter."], [300, 525], [0, 0]),
        # 全大寫的頁面每行都大寫開頭 → 不拆
        (["DID YOU FIND ME", "AND ALL THE OTHER"], [300, 525], [0, 0]),
    ],
)
def test_split_list_items(texts: list[str], widths: list[int], expected: list[int]) -> None:
    assert split_list_items(_rows(*widths), texts, [0] * len(texts)) == expected


def test_split_list_items_keeps_other_paragraphs_and_interleaved_columns() -> None:
    # 兩欄的行交錯排列（0、1 是左欄，2、3 是右欄）；只有左欄該拆
    boxes = [
        LineBox(0, 0, 200, 20),
        LineBox(600, 0, 300, 20),
        LineBox(0, 30, 300, 20),
        LineBox(600, 30, 300, 20),
    ]
    texts = ["Item one", "The text goes on", "Item two", "and on and on."]
    assert split_list_items(boxes, texts, [0, 1, 0, 1]) == [0, 2, 1, 2]


def test_split_list_items_ignores_full_width_title() -> None:
    # 第一行是寫滿整欄的標題；內文參差不齊，下一行以人名開頭也不該拆
    widths = [600, 480, 470, 485, 475]
    texts = [
        "Questions 98-100 refer to the following talk.",
        "Good evening. We are thrilled to welcome",
        "Society members to our opening night.",
        "Please join me in welcoming our host",
        "Frederic Bonnet, who starts tonight.",
    ]
    assert split_list_items(_rows(*widths), texts, [0] * 5) == [0] * 5


def test_split_list_items_skips_mostly_capital_text_with_recognition_noise() -> None:
    texts = ["DID YOU FIND ME THE", "AP PEAR ORLS OReE"]  # 辨識錯出小寫 e
    assert split_list_items(_rows(300, 525), texts, [0, 0]) == [0, 0]


def test_split_list_items_separates_a_title_and_checklist() -> None:
    # 實拍 CHECKLIST 卡：標題和兩個清單項目行距一樣，被分在同一段
    boxes = [LineBox(424, 760, 196, 46), LineBox(356, 828, 322, 59), LineBox(360, 872, 402, 72)]
    texts = ["CHECKLIST", "A row in height order", "A person wearing a red tie"]
    assert split_list_items(boxes, texts, [0, 0, 0]) == [0, 1, 2]


def test_group_paragraphs_splits_spaced_out_dialogue_but_keeps_wrapped_lines() -> None:
    # 課本對話：每句之間空一個多行高，最後一句太長換行（行距很小）
    tops = [0, 125, 250, 375, 500, 560]  # 句與句之間空 1.5 行高，換行只空 0.2 行高
    boxes = [LineBox(0, top, 400, 50) for top in tops]
    assert group_paragraphs(boxes) == [0, 1, 2, 3, 4, 4]


def test_group_paragraphs_splits_dialogue_without_wrapped_lines() -> None:
    boxes = [
        LineBox(0, top, 400, 50) for top in (0, 115, 230, 345)
    ]  # 每句之間空 1.3 行高，沒有換行的句子
    assert group_paragraphs(boxes) == [0, 1, 2, 3]


def test_group_paragraphs_keeps_evenly_spaced_prose_together() -> None:
    boxes = [LineBox(0, top, 400, 50) for top in (0, 72, 146, 218, 292)]  # 行距約 0.45 行高
    assert group_paragraphs(boxes) == [0, 0, 0, 0, 0]


def test_group_paragraphs_ignores_overlapping_boxes_as_wrap_reference() -> None:
    # 內文行距 0.56 行高，其中一對行框重疊（行距 0）：不能因此把每行拆開
    tops = [0, 78, 128, 206, 284, 362]
    boxes = [LineBox(0, top, 400, 50) for top in tops]
    assert group_paragraphs(boxes) == [0, 0, 0, 0, 0, 0]
