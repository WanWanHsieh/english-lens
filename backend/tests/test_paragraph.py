import pytest

from elens_backend.paragraph import build_paragraphs, group_paragraphs, join_hyphenated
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
