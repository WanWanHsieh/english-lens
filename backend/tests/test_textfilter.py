import pytest

from elens_backend.textfilter import looks_english

WORDS = {"why", "that", "interesting", "find", "boring", "use", "all", "time", "hirer", "ira"}


def _is_word(token: str) -> bool:
    return token.lower() in WORDS


@pytest.mark.parametrize(
    "text",
    [
        "Why is that interesting?",
        "No, I find it boring.",
        "I use it all the time!",
        "Are you on Instagram?",  # 首字大寫的字典外單字當成專有名詞
        "OK.",
    ],
)
def test_keeps_english_lines(text: str) -> None:
    assert looks_english(text, _is_word)


@pytest.mark.parametrize(
    "text",
    [
        "E /)",  # 數字標題、音符圖示
        ":[0] E]",
        "41(5]]",
        "RD 7",  # 中文字被拆成零碎字母
        "I L IG IE 7",
        '9--HIRER IG . IRA R SINAR H"',  # 全大寫亂碼，就算碰巧有字典裡的字
        "2024",
        "",
    ],
)
def test_drops_garbage_lines(text: str) -> None:
    assert not looks_english(text, _is_word)
