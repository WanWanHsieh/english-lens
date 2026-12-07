import itertools

import numpy as np
import numpy.typing as npt
import pytest

from elens_ml import lexicon as lexicon_module
from elens_ml.charset import BLANK_INDEX, NUM_CLASSES, encode
from elens_ml.lexicon import Lexicon, correct_line, ctc_log_likelihood, log_softmax


def _confident(text: str, steps: int = 40, sure: float = 8.0) -> npt.NDArray[np.float64]:
    """做一張「模型很確定看到 text」的假輸出：每個字元後面接一個 blank。"""
    logits = np.zeros((steps, NUM_CLASSES))
    path = [index for label in encode(text) for index in (label, BLANK_INDEX)]
    path += [BLANK_INDEX] * (steps - len(path))
    for t, index in enumerate(path):
        logits[t, index] = sure
    return log_softmax(logits)


def test_ctc_likelihood_prefers_the_decoded_text() -> None:
    probs = _confident("hello")
    assert ctc_log_likelihood(probs, "hello") > ctc_log_likelihood(probs, "helo")
    assert ctc_log_likelihood(probs, "hello") > -2.0  # 幾乎只有一條路徑
    assert ctc_log_likelihood(probs, "x" * 50) == float("-inf")  # 比時間步還長
    assert ctc_log_likelihood(probs, "中文") == float("-inf")


def test_ctc_likelihood_matches_brute_force_on_tiny_input() -> None:
    rng = np.random.default_rng(0)
    probs = log_softmax(rng.normal(size=(4, NUM_CLASSES)))
    a, b = encode("ab")
    total = 0.0
    # 窮舉只用 {blank, a, b} 三個類別的所有路徑
    labels = [BLANK_INDEX, a, b]
    for p0 in labels:
        for p1 in labels:
            for p2 in labels:
                for p3 in labels:
                    seq = [p0, p1, p2, p3]
                    collapsed = [x for i, x in enumerate(seq) if i == 0 or x != seq[i - 1]]
                    if [x for x in collapsed if x != BLANK_INDEX] == [a, b]:
                        total += float(np.exp(sum(probs[t, x] for t, x in enumerate(seq))))
    assert ctc_log_likelihood(probs, "ab") == pytest.approx(np.log(total))


def test_lexicon_candidates() -> None:
    lexicon = Lexicon.from_words(["effluent", "we", "look", "cat", "cart", "car", "New-York"])
    assert "effluent" in lexicon.candidates("efluent")
    assert "we look" in lexicon.candidates("welook")
    assert {"cat", "cart", "car"} <= lexicon.candidates("cax") | lexicon.candidates("carx")
    assert "We" in lexicon and "new-york" not in lexicon


def test_correct_line_fixes_oov_words_when_the_image_agrees() -> None:
    lexicon = Lexicon.from_words(["we", "look", "at", "the", "effluent"])
    # 模型在 l 的位置猶豫（effluent 的第二個 f 很淡）：原文和修正後機率差不多，字典加分讓它換掉
    probs = _confident("the efluent")
    assert correct_line("the efluent", probs, lexicon, bonus=30.0) == "the effluent"
    # 加分不夠時保留原文（例如人名）
    assert correct_line("the efluent", probs, lexicon, bonus=0.0) == "the efluent"


def test_correct_line_splits_glued_words_and_keeps_case_and_punctuation() -> None:
    lexicon = Lexicon.from_words(["we", "look", "at", "it"])
    text = "Welook at it."
    probs = _confident("We look at it.", steps=60)
    assert correct_line(text, probs, lexicon) == "We look at it."


def _torn(text: str, wrong: str, right: str, steps: int = 60) -> npt.NDArray[np.float64]:
    """模型輸出 text，但在 wrong 字元的位置也給 right 不低的機率（細長筆畫看不太清楚）。"""
    logits = np.zeros((steps, NUM_CLASSES))
    path = [index for label in encode(text) for index in (label, BLANK_INDEX)]
    path += [BLANK_INDEX] * (steps - len(path))
    for t, index in enumerate(path):
        logits[t, index] = 8.0
    (wrong_label,), (right_label,) = encode(wrong), encode(right)
    for t, index in enumerate(path):
        if index == wrong_label:
            logits[t, right_label] = 7.0
    return log_softmax(logits)


@pytest.mark.parametrize(
    ("text", "wrong", "expected"),
    [
        ("Cheesel", "l", "Cheese!"),
        ("Wow, you look greatl", "l", "Wow, you look great!"),
        ("[ want to see it", "[", "I want to see it"),
        ("l want to see it", "l", "I want to see it"),
    ],
)
def test_correct_line_fixes_bangs_and_i_read_as_thin_strokes(
    text: str, wrong: str, expected: str
) -> None:
    lexicon = Lexicon.from_words(
        ["cheese", "wow", "you", "look", "great", "want", "to", "see", "it"]
    )
    right = "I" if expected.startswith("I ") else "!"
    assert correct_line(text, _torn(text, wrong, right), lexicon) == expected


def test_correct_line_keeps_real_words_ending_in_l() -> None:
    lexicon = Lexicon.from_words(["will", "see", "daniel"])
    for text in ("I will see", "Daniel", "Pascal"):  # Pascal：不在表裡，去掉 l 也不是單字
        probs = _torn(text, "l", "!")
        assert correct_line(text, probs, lexicon) == text
    # 字母後面的 1（圖號、腳註上標）不當成 !
    figure = Lexicon.from_words(["see", "figure"])
    assert correct_line("see Figure1", _torn("see Figure1", "1", "!"), figure) == "see Figure1"


def _brute_force(probs: npt.NDArray[np.float64], target: list[int], alphabet: list[int]) -> float:
    total = 0.0
    for seq in itertools.product(alphabet, repeat=probs.shape[0]):
        collapsed = [x for i, x in enumerate(seq) if i == 0 or x != seq[i - 1]]
        if [x for x in collapsed if x != BLANK_INDEX] == target:
            total += float(np.exp(sum(probs[t, x] for t, x in enumerate(seq))))
    return float(np.log(total)) if total > 0 else float("-inf")


@pytest.mark.parametrize(("text", "steps"), [("", 3), ("a", 3), ("aa", 3), ("aa", 5), ("aba", 4)])
def test_ctc_likelihood_edge_cases_match_brute_force(text: str, steps: int) -> None:
    rng = np.random.default_rng(1)
    probs = log_softmax(rng.normal(size=(steps, NUM_CLASSES)))
    a, b = encode("ab")
    expected = _brute_force(probs, encode(text), [BLANK_INDEX, a, b])
    assert ctc_log_likelihood(probs, text) == pytest.approx(expected)


def test_ctc_likelihood_repeated_letters_need_a_blank_in_between() -> None:
    probs = log_softmax(np.zeros((1, NUM_CLASSES)))
    assert ctc_log_likelihood(probs, "aa") == float("-inf")


def test_correct_line_keeps_known_words_apostrophes_hyphens_and_upper_case() -> None:
    lexicon = Lexicon.from_words(["we", "look", "at", "it", "example"])
    text = "we look at it"
    assert correct_line(text, _confident(text, steps=60), lexicon) == text
    assert correct_line("WELOOK", _confident("WE LOOK", steps=60), lexicon) == "WE LOOK"
    # 撇號、連字號、行尾斷字都不修
    for text in ["we don't look", "we look exam-", "a well-kown fact"]:
        assert correct_line(text, _confident(text, steps=60), lexicon, bonus=100) == text


def test_correct_line_fixes_several_words_in_one_line() -> None:
    lexicon = Lexicon.from_words(["we", "look", "at", "the", "effluent", "today", "now"])
    probs = _confident("We look at the effluent today now", steps=90)
    fixed = correct_line("Welook at the efluent today now", probs, lexicon)
    assert fixed == "We look at the effluent today now"


def test_correct_line_stops_when_the_budget_is_used_up(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lexicon_module, "MAX_EVALUATIONS_PER_LINE", 1)
    lexicon = Lexicon.from_words(["we", "look", "at", "the", "effluent"])
    probs = _confident("We look at the effluent", steps=80)
    # 從右往左：effluent 只有 1 個候選，用掉預算；Welook 的候選超過預算，保持原樣
    assert correct_line("Welook at the efluent", probs, lexicon) == "Welook at the effluent"
