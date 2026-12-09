import threading
from collections.abc import Sequence
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from elens_backend.app import MAX_TRANSLATE_PARAGRAPHS, create_app
from elens_backend.dictionary import LookupResult
from elens_backend.engines import Engines
from elens_backend.translate import (
    Translator,
    TranslatorBusyError,
    TranslatorUnavailableError,
    default_translator,
    first_gloss,
    make_paragraph_translator,
    replace_leftover_english,
    split_sentences,
    tidy_chinese,
)


def test_split_sentences_keeps_quotes_and_skips_lowercase_breaks() -> None:
    text = 'What do skiers eat?  Frosted flakes!\nHe said "Hi." then left. OK.'
    assert split_sentences(text) == [
        "What do skiers eat?",
        "Frosted flakes!",
        'He said "Hi." then left.',
        "OK.",
    ]
    assert split_sentences("   ") == []


def test_tidy_chinese_uses_full_width_punctuation() -> None:
    assert tidy_chinese("滑雪者早餐吃什麼? 冰霜片!") == "滑雪者早餐吃什麼？冰霜片！"
    assert tidy_chinese("用 Python 寫程式, 很好") == "用 Python 寫程式，很好"


def test_paragraph_translator_translates_all_sentences_in_one_batch() -> None:
    batches: list[list[str]] = []

    def fake(sentences: list[str]) -> list[str]:
        batches.append(sentences)
        return [f"<{s}>" for s in sentences]

    translate = make_paragraph_translator(fake)
    assert translate(["One. Two.", "", "Three"]) == ["<One.><Two.>", "", "<Three>"]
    assert batches == [["One.", "Two.", "Three"]]


def test_translator_loads_once_and_retries_after_failure() -> None:
    calls = 0

    def loader() -> Translator:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise TranslatorUnavailableError("not yet")
        return lambda paragraphs: [p.upper() for p in paragraphs]  # type: ignore[return-value]

    translator = Translator(loader)  # type: ignore[arg-type]
    with pytest.raises(TranslatorUnavailableError):
        translator(["a"])
    assert translator(["a"]) == ["A"]
    assert translator(["b"]) == ["B"]
    assert calls == 2


def test_default_translator_reports_missing_model(tmp_path: Path) -> None:
    with pytest.raises(TranslatorUnavailableError, match="找不到翻譯模型檔"):
        default_translator(tmp_path)(["Hello."])


def _client(translator: object) -> TestClient:
    return TestClient(create_app(Engines({}), translator=translator))  # type: ignore[arg-type]


def _echo(paragraphs: Sequence[str]) -> list[str]:
    return [f"中文：{p}" for p in paragraphs]


@pytest.mark.parametrize(
    ("meanings", "expected"),
    [
        (["n. 粗藍布, 勞動布, 粗藍布褲子"], "粗藍布"),
        (["n. [伊斯蘭教]麥加朝聖"], "麥加朝聖"),
        (["vt. 拖（船）；拉"], "拖"),
        (["vt. & vi. 做, 進行"], "做"),
        ([], None),
    ],
)
def test_first_gloss(meanings: list[str], expected: str | None) -> None:
    assert first_gloss(meanings) == expected


_GLOSSARY = {"dungarees": "粗藍布", "bonnet": "軟帽"}


@pytest.mark.parametrize(
    ("source", "chinese", "expected"),
    [
        # 模型照抄還拼錯 → 換成字典中文
        ("A child in yellow dungarees", "一個孩子在黃色的dungareses。", "一個孩子在黃色的粗藍布。"),
        # 字典查不到 → 用原文的正確拼法
        ("We met the zorblax today.", "我們今天遇到了 zorblaxes。", "我們今天遇到了 zorblax。"),
        # 人名地名（原文只大寫開頭出現）保留原文
        ("Please welcome Mr. Bonnet.", "請歡迎 Bonnet 先生。", "請歡迎 Bonnet 先生。"),
        # 縮寫、太短的字、和原文不像的字都不動
        ("The CEO said ok.", "CEO 說 ok。", "CEO 說 ok。"),
        ("Hello there.", "你好 Python。", "你好 Python。"),
    ],
)
def test_replace_leftover_english(source: str, chinese: str, expected: str) -> None:
    assert replace_leftover_english(source, chinese, _GLOSSARY.get) == expected


class _OneWordDictionary:
    def lookup(self, raw: str) -> LookupResult | None:
        if raw != "dungarees":
            return None
        return LookupResult(
            "dungarees", "dungarees", None, "uk", None, False, ["n. 粗藍布, 工作服"], "ecdict"
        )


def test_translate_endpoint_replaces_leftover_english_with_dictionary() -> None:
    def leave_english(paragraphs: Sequence[str]) -> list[str]:
        return ["黃色的dungareses。" for _ in paragraphs]

    app = create_app(Engines({}), translator=leave_english, dictionary=_OneWordDictionary())  # type: ignore[arg-type]
    response = TestClient(app).post("/api/translate", json={"paragraphs": ["yellow dungarees"]})
    assert response.json() == {"translations": ["黃色的粗藍布。"]}


def test_translate_endpoint_returns_one_translation_per_paragraph() -> None:
    response = _client(_echo).post("/api/translate", json={"paragraphs": ["Hi.", "Bye."]})
    assert response.status_code == 200
    assert response.json() == {"translations": ["中文：Hi.", "中文：Bye."]}


@pytest.mark.parametrize(
    ("paragraphs", "status"),
    [
        (["x"] * (MAX_TRANSLATE_PARAGRAPHS + 1), 413),
        (["x" * 3001], 413),
        (["x" * 3000] * 7, 413),
    ],
)
def test_translate_endpoint_limits_size(paragraphs: list[str], status: int) -> None:
    response = _client(_echo).post("/api/translate", json={"paragraphs": paragraphs})
    assert response.status_code == status
    assert isinstance(response.json()["detail"], str)


def test_split_sentences_chunks_very_long_sentences() -> None:
    chunks = split_sentences(" ".join(["word"] * 250))
    assert [len(c.split()) for c in chunks] == [120, 120, 10]


def test_translator_gives_up_when_busy() -> None:
    started, release = threading.Event(), threading.Event()

    def slow(paragraphs: Sequence[str]) -> list[str]:
        started.set()
        release.wait(5)
        return list(paragraphs)

    translator = Translator(lambda: slow, wait_seconds=0.05)
    worker = threading.Thread(target=translator, args=(["a"],))
    worker.start()
    started.wait(5)
    with pytest.raises(TranslatorBusyError):
        translator(["b"])
    release.set()
    worker.join()
    assert translator(["c"]) == ["c"]


def test_translate_endpoint_without_model() -> None:
    def missing(paragraphs: Sequence[str]) -> list[str]:
        raise TranslatorUnavailableError("找不到翻譯模型檔")

    response = _client(missing).post("/api/translate", json={"paragraphs": ["Hi."]})
    assert response.status_code == 503
    assert "翻譯模型" in response.json()["detail"]


@pytest.mark.skipif(
    not Path("D:/english-lens/models/opus-mt-en-zh-ct2/model.bin").is_file(),
    reason="只在有翻譯模型的開發機上跑",
)
def test_real_model_translates_to_traditional_chinese() -> None:
    translate = default_translator(Path("D:/english-lens/models/opus-mt-en-zh-ct2"))
    [result] = translate(["The management team will review the software budget."])
    assert "軟體" in result
    assert "预算" not in result
