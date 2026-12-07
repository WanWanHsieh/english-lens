import csv
import json
from collections.abc import Iterator
from pathlib import Path

import pytest

from elens_backend.dictionary import Dictionary, normalize_query
from elens_backend.dictionary_build import (
    build,
    clean_meanings,
    merge_toeic,
    parse_exchange,
    read_ecdict,
)

_COLUMNS = ["word", "phonetic", "definition", "translation", "pos", "collins", "oxford"]
_COLUMNS += ["tag", "bnc", "frq", "exchange", "detail", "audio"]
_ROWS = [
    # word, phonetic, translation, tag, bnc, frq, exchange
    ("go", "gou", "vi. 去, 走\\r\\nn. 尝试", "zk", "44", "35", "i:going/p:went/d:gone/3:goes"),
    ("went", "went", "go的过去式", "", "0", "0", "0:go/1:p"),
    ("saw", "sɔ:", "n. 锯子\\nsee的过去式", "", "3000", "3000", "0:see/1:p"),
    ("see", "si:", "vt. 看见", "zk", "60", "60", "p:saw/d:seen"),
    ("manager", "'mænidʒә", "n. 经理\\n[计] 管理器", "cet4", "508", "877", "s:managers"),
    ("Manager", "'mænidʒә", "n. 大写的条目", "", "100", "100", ""),
    ("Paris", "'pæris", "n. 巴黎", "", "900", "900", ""),
    ("agenda", "ә'dʒendә", "n. 议程", "", "3026", "2130", "s:agendas"),
    ("rareword", "'rєәwә:d", "n. 罕见", "", "90000", "0", ""),  # 太罕見：不收
    ("ice cream", "", "n. 冰淇淋", "zk", "100", "100", ""),  # 片語：不收
    ("medic", "", "[医] 医生\\n[医] 军医", "", "4000", "4000", ""),  # 只有專業領域的行
]


def _identity(text: str) -> str:
    return text


def _write_ecdict(path: Path) -> Path:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=_COLUMNS)
        writer.writeheader()
        for word, phonetic, translation, tag, bnc, frq, exchange in _ROWS:
            row = dict.fromkeys(_COLUMNS, "")
            row |= {"word": word, "phonetic": phonetic, "translation": translation}
            row |= {"tag": tag, "bnc": bnc, "frq": frq, "exchange": exchange}
            writer.writerow(row)
    return path


def _write_toeic(root: Path) -> Path:
    (root / "data").mkdir(parents=True)
    (root / "tools").mkdir()
    words = [
        {
            "word": "agenda",
            "kk": "[əˋdʒɛndə]",
            "senses": [{"pos": "n.", "zh": ["議程", "議事日程"]}],
        },
        {"word": "negotiate", "kk": "[nɪˋgoʃɪˌet]", "senses": []},
    ]
    script = (
        "// 註解裡也有 [方括號]\nwindow.WORDS = " + json.dumps(words, ensure_ascii=False) + ";\n"
    )
    (root / "data" / "words.js").write_text(script, encoding="utf-8")
    ref = {"agenda": {"ipa": "/əˈdʒɛndə/", "pos": "n.", "meaning_zh": "議程"}}
    (root / "tools" / "ref_ipa.json").write_text(json.dumps(ref), encoding="utf-8")
    return root


@pytest.fixture
def dictionary(tmp_path: Path) -> Iterator[Dictionary]:
    output = tmp_path / "dict.sqlite"
    build(
        _write_ecdict(tmp_path / "ecdict.csv"), _write_toeic(tmp_path / "toeic"), output, _identity
    )
    words = Dictionary(output)
    yield words
    words.close()


def test_parse_exchange() -> None:
    assert parse_exchange("0:go/1:p") == {"0": "go", "1": "p"}
    assert parse_exchange("") == {}


def test_clean_meanings_drops_domain_lines_and_limits_count() -> None:
    assert clean_meanings("n. 经理\\n[计] 管理器", _identity) == ["n. 经理"]
    assert clean_meanings("[医] 医生", _identity) == ["[医] 医生"]  # 只有專業行就留著
    many = "\\n".join(f"n. 第{i}" for i in range(6))
    assert len(clean_meanings(many, _identity)) == 4


def test_clean_meanings_converts_text() -> None:
    assert clean_meanings("n. 软件", lambda text: text.replace("软件", "軟體")) == ["n. 軟體"]


def test_read_ecdict_filters_and_maps_forms(tmp_path: Path) -> None:
    entries, forms = read_ecdict(_write_ecdict(tmp_path / "e.csv"), _identity)
    assert "rareword" not in entries
    assert "ice cream" not in entries
    assert "went" not in entries  # 只說明字形的條目改走變化形表
    assert forms["went"] == "go"
    assert forms["managers"] == "manager"
    assert "saw" in entries  # saw 還有「鋸子」的意思
    assert entries["manager"].meanings == ["n. 经理"]  # 小寫那筆優先
    assert entries["paris"].kk == "[ˋpærɪs]"
    assert entries["go"].kk_approx
    assert entries["go"].meanings == ["vi. 去, 走", "n. 尝试"]  # 字面的 \r 要拿掉


def test_merge_toeic_overrides_kk_and_meanings(tmp_path: Path) -> None:
    entries, _ = read_ecdict(_write_ecdict(tmp_path / "e.csv"), _identity)
    assert merge_toeic(entries, _write_toeic(tmp_path / "toeic")) == 2
    agenda = entries["agenda"]
    assert (agenda.kk, agenda.kk_approx, agenda.source) == ("[əˋdʒɛndə]", False, "toeic-app")
    assert (agenda.ipa, agenda.ipa_accent) == ("əˈdʒɛndə", "us")
    assert agenda.meanings == ["n. 議程、議事日程"]
    assert entries["negotiate"].ipa is None  # ECDICT 沒有收的字也加進來


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Hello,", "hello"),
        ('"Manager’s"', "manager's"),
        ("well-known.", "well-known"),
        ("123", None),
        ("", None),
        ("a" * 41, None),
        ("naïve", None),
        ("3rd", None),  # 數字不能被當成標點去掉（不然會查到 rd）
        ("mp3", None),
        ("café", None),
    ],
)
def test_normalize_query(raw: str, expected: str | None) -> None:
    assert normalize_query(raw) == expected


def test_lookup_entry(dictionary: Dictionary) -> None:
    found = dictionary.lookup("Manager,")
    assert found is not None
    assert (found.word, found.lemma, found.kk, found.kk_approx) == (
        "manager",
        "manager",
        "[ˋmænɪdʒɚ]",
        True,
    )
    assert found.ipa == "ˈmænɪdʒə"
    assert found.meanings == ["n. 经理"]


def test_lookup_resolves_forms_and_possessive(dictionary: Dictionary) -> None:
    went = dictionary.lookup("went")
    assert went is not None and went.lemma == "go"
    managers = dictionary.lookup("managers")
    assert managers is not None and managers.lemma == "manager"
    possessive = dictionary.lookup("manager’s")
    assert possessive is not None and possessive.lemma == "manager"
    saw = dictionary.lookup("saw")
    assert saw is not None and saw.lemma == "saw"


def test_lookup_toeic_word(dictionary: Dictionary) -> None:
    found = dictionary.lookup("agenda")
    assert found is not None
    assert (found.kk, found.kk_approx, found.source) == ("[əˋdʒɛndə]", False, "toeic-app")


def test_lookup_missing(dictionary: Dictionary) -> None:
    assert dictionary.lookup("zzzz") is None
    assert dictionary.lookup("!!!") is None


def test_dictionary_requires_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        Dictionary(tmp_path / "missing.sqlite")


def test_dictionary_is_read_only(dictionary: Dictionary) -> None:
    import sqlite3

    with pytest.raises(sqlite3.OperationalError):
        dictionary._db.execute("DELETE FROM entries")
