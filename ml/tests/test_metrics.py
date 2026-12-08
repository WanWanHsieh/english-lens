import numpy as np
import pytest

from elens_ml.charset import BLANK_INDEX, NUM_CLASSES, decode, encode
from elens_ml.metrics import (
    character_error_rate,
    edit_distance,
    greedy_decode,
    line_confidence,
    word_error_rate,
)


def test_encode_decode_round_trip() -> None:
    text = 'Room 204: "$9.99" (a.m.)'
    indices = encode(text)
    assert BLANK_INDEX not in indices
    assert max(indices) < NUM_CLASSES
    assert decode(indices) == text


def test_encode_rejects_unknown_characters() -> None:
    with pytest.raises(ValueError, match="é"):
        encode("café")


def _one_hot_path(path: list[int]) -> np.ndarray:
    logits = np.zeros((1, len(path), NUM_CLASSES), dtype=np.float32)
    for t, index in enumerate(path):
        logits[0, t, index] = 1.0
    return logits


def test_greedy_decode_merges_repeats_but_keeps_blank_separated_letters() -> None:
    h, e, l, o = encode("helo")  # noqa: E741
    blank = BLANK_INDEX
    path = [h, h, blank, e, l, l, blank, l, o, o]
    assert greedy_decode(_one_hot_path(path)) == ["hello"]


def test_greedy_decode_all_blank_is_empty() -> None:
    assert greedy_decode(_one_hot_path([BLANK_INDEX] * 4)) == [""]


def test_line_confidence_ignores_blank_frames() -> None:
    (a,) = encode("a")
    logits = np.zeros((3, NUM_CLASSES), dtype=np.float32)
    logits[0, BLANK_INDEX] = 50.0  # blank 很確定，不算進分數
    logits[1, a] = 50.0  # 很確定是 a
    logits[2, a] = np.log(3.0)  # a 只略勝其他類別
    sure = 1.0
    unsure = 3.0 / (3.0 + NUM_CLASSES - 1)
    assert line_confidence(logits) == pytest.approx((sure + unsure) / 2, rel=1e-6)


def test_line_confidence_all_blank_is_zero() -> None:
    assert line_confidence(_one_hot_path([BLANK_INDEX] * 4)[0]) == 0.0


@pytest.mark.parametrize(
    ("reference", "hypothesis", "distance"),
    [("kitten", "sitting", 3), ("", "abc", 3), ("same", "same", 0), ("abc", "", 3)],
)
def test_edit_distance(reference: str, hypothesis: str, distance: int) -> None:
    assert edit_distance(reference, hypothesis) == distance


def test_error_rates() -> None:
    references = ["the cat sat", "on a mat"]
    hypotheses = ["the cat sat", "on a hat"]
    assert character_error_rate(references, hypotheses) == pytest.approx(1 / 19)
    assert word_error_rate(references, hypotheses) == pytest.approx(1 / 6)


def test_error_rate_validation() -> None:
    with pytest.raises(ValueError, match="數量"):
        character_error_rate(["a"], [])
    with pytest.raises(ValueError, match="空"):
        character_error_rate([""], [""])
