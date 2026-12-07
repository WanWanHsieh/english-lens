"""建字典：把 ECDICT 和 toeic-app 的資料整理成後端用的唯讀 SQLite。

只在開發機上執行一次（需要 dev 群組的 opencc 做簡轉繁）；產出的 SQLite 跟著套件 commit，
執行期與 Docker 都不需要 ECDICT 原檔。

    uv run elens-build-dict --ecdict D:/datasets/ecdict/ecdict.csv --toeic ../toeic-app
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sqlite3
from collections.abc import Callable, Iterable, Iterator
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from elens_backend.phonetics import ipa_to_kk, normalize_ipa

DEFAULT_OUTPUT = Path(__file__).parent / "resources" / "dictionary.sqlite"
MAX_RANK = 50_000  # BNC 或當代語料庫詞頻排名在這之內的字才收
MAX_MEANING_LINES = 4

_WORD = re.compile(r"[a-z][a-z'-]*")
# went 的中文是「go的过去式」：這種只說明字形的條目，改查原形
_FORM_ONLY = re.compile(r"的(过去式|过去分词|现在分词|复数|比较级|最高级|第三人称)")
# 原形條目 exchange 裡的變化形代號：過去式、過去分詞、現在分詞、第三人稱、比較級、最高級、複數
_FORM_CODES = frozenset("pdi3rts")

Converter = Callable[[str], str]


@dataclass
class Entry:
    word: str
    ipa: str | None
    ipa_accent: str  # "uk"：ECDICT 英式；"us"：toeic-app 美式
    kk: str | None
    kk_approx: bool
    meanings: list[str]
    source: str  # "ecdict" 或 "toeic-app"


def _rank(value: str) -> int:
    return int(value) if value.isdigit() and int(value) > 0 else 0


def _keep(row: dict[str, str]) -> bool:
    ranks = [_rank(row["bnc"]), _rank(row["frq"])]
    return any(0 < r <= MAX_RANK for r in ranks) or bool(row["tag"].strip())


def _split_lines(translation: str) -> tuple[list[str], list[str]]:
    """ECDICT 的中文用字面的「\\n」分行。

    回傳（一般的行, 全部的行）；「[医]」這類專業領域的行不算一般。
    """
    text = translation.replace("\\r", "").replace("\\n", "\n")
    lines = [line.strip() for line in text.splitlines()]
    lines = [line for line in lines if line]
    return [line for line in lines if not line.startswith("[")], lines


def _is_form_only(translation: str) -> bool:
    """每一行都只是在說明字形（went：go的过去式）才算；saw 還有「鋸子」的意思，要保留。"""
    general, _ = _split_lines(translation)
    return bool(general) and all(_FORM_ONLY.search(line) for line in general)


def parse_exchange(exchange: str) -> dict[str, str]:
    """「0:go/1:p」→ {"0": "go", "1": "p"}。"""
    parts = (item.split(":", 1) for item in exchange.split("/") if ":" in item)
    return {code: value.strip() for code, value in parts}


def clean_meanings(translation: str, convert: Converter) -> list[str]:
    """去掉專業領域的行（除非只有那些），最多留幾行並轉繁體。"""
    general, lines = _split_lines(translation)
    return [convert(line) for line in (general or lines)[:MAX_MEANING_LINES]]


def read_ecdict(path: Path, convert: Converter) -> tuple[dict[str, Entry], dict[str, str]]:
    """回傳（字 → 條目, 變化形 → 原形）。字一律小寫；大小寫不同的同一個字，優先留小寫那筆。"""
    entries: dict[str, Entry] = {}
    lowercase_seen: set[str] = set()
    forms: dict[str, str] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            original = row["word"].strip()
            word = original.lower()
            if not _WORD.fullmatch(word) or not _keep(row):
                continue
            exchange = parse_exchange(row["exchange"])
            lemma = exchange.get("0", "").lower()
            if lemma and lemma != word and _is_form_only(row["translation"]):
                forms.setdefault(word, lemma)
                continue
            for code, form in exchange.items():
                form = form.lower()
                if code in _FORM_CODES and _WORD.fullmatch(form) and form != word:
                    forms.setdefault(form, word)
            if word in entries and (word in lowercase_seen or original != word):
                continue  # 已經有一筆，而且不是「小寫取代大寫」的情況
            if original == word:
                lowercase_seen.add(word)
            ipa = normalize_ipa(row["phonetic"]) if row["phonetic"] else None
            entries[word] = Entry(
                word=word,
                ipa=ipa,
                ipa_accent="uk",
                kk=ipa_to_kk(ipa, word) if ipa else None,
                kk_approx=True,
                meanings=clean_meanings(row["translation"], convert),
                source="ecdict",
            )
    return entries, forms


def _load_js_array(text: str) -> list[dict[str, object]]:
    """toeic-app 的 words.js 是「window.WORDS = [...]」：取「= [」到最後一個 ] 當 JSON。

    不直接找第一個 [，因為檔頭註解裡也可能有 [。
    """
    marker = re.search(r"=\s*\[", text)
    if marker is None:
        raise ValueError("words.js 找不到「= [」")
    start, end = marker.end() - 1, text.rindex("]")
    data = json.loads(text[start : end + 1])
    if not isinstance(data, list):
        raise ValueError("words.js 格式不對")
    return data


def _toeic_meanings(senses: object) -> list[str]:
    meanings: list[str] = []
    if not isinstance(senses, list):
        return meanings
    for sense in senses:
        if isinstance(sense, dict) and isinstance(sense.get("zh"), list):
            pos = str(sense.get("pos", "")).strip()
            zh = "、".join(str(item) for item in sense["zh"])
            meanings.append(f"{pos} {zh}".strip())
    return meanings


def merge_toeic(entries: dict[str, Entry], toeic_dir: Path) -> int:
    """用 toeic-app 的手工資料覆蓋：KK 與中文來自 words.js，美式 IPA 來自 ref_ipa.json。

    toeic-app 只讀不改。回傳合併了幾個字。
    """
    words = _load_js_array((toeic_dir / "data" / "words.js").read_text(encoding="utf-8"))
    ref_path = toeic_dir / "tools" / "ref_ipa.json"
    ref = json.loads(ref_path.read_text(encoding="utf-8")) if ref_path.exists() else {}
    merged = 0
    for item in words:
        word = str(item.get("word", "")).strip().lower()
        kk = str(item.get("kk", "")).strip()
        if not _WORD.fullmatch(word) or not kk:
            continue
        entry = entries.get(word) or Entry(word, None, "uk", None, True, [], "toeic-app")
        entry.kk = kk
        entry.kk_approx = False
        entry.meanings = _toeic_meanings(item.get("senses")) or entry.meanings
        entry.source = "toeic-app"
        ref_item = ref.get(word)
        if isinstance(ref_item, dict) and ref_item.get("ipa"):
            entry.ipa = str(ref_item["ipa"]).strip("/ ")
            entry.ipa_accent = "us"
        entries[word] = entry
        merged += 1
    return merged


_SCHEMA = """
CREATE TABLE entries (
    word TEXT PRIMARY KEY,
    ipa TEXT,
    ipa_accent TEXT NOT NULL,
    kk TEXT,
    kk_approx INTEGER NOT NULL,
    meanings TEXT NOT NULL,
    source TEXT NOT NULL
) WITHOUT ROWID;
CREATE TABLE forms (
    form TEXT PRIMARY KEY,
    lemma TEXT NOT NULL
) WITHOUT ROWID;
"""


def _entry_rows(entries: Iterable[Entry]) -> Iterator[tuple[object, ...]]:
    for e in entries:
        meanings = json.dumps(e.meanings, ensure_ascii=False)
        yield (e.word, e.ipa, e.ipa_accent, e.kk, int(e.kk_approx), meanings, e.source)


def write_sqlite(entries: dict[str, Entry], forms: dict[str, str], output: Path) -> None:
    """寫到暫存檔再換名，建到一半失敗不會留下壞掉的字典。"""
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = output.with_suffix(".tmp")
    temp.unlink(missing_ok=True)
    with closing(sqlite3.connect(temp)) as db:
        db.executescript(_SCHEMA)
        rows = _entry_rows(entries[word] for word in sorted(entries))
        db.executemany("INSERT INTO entries VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
        db.executemany(
            "INSERT INTO forms VALUES (?, ?)",
            sorted((f, lemma) for f, lemma in forms.items() if lemma in entries),
        )
        db.commit()
        db.execute("VACUUM")
    temp.replace(output)


def build(ecdict: Path, toeic_dir: Path | None, output: Path, convert: Converter) -> str:
    entries, forms = read_ecdict(ecdict, convert)
    merged = merge_toeic(entries, toeic_dir) if toeic_dir else 0
    forms = {f: lemma for f, lemma in forms.items() if f not in entries}
    write_sqlite(entries, forms, output)
    return f"{len(entries)} 個字、{len(forms)} 個變化形（toeic-app 合併 {merged} 個）→ {output}"


def _opencc_converter() -> Converter:
    import opencc  # type: ignore[import-untyped]  # 只在建字典時需要（dev 群組）

    converter = opencc.OpenCC("s2twp")  # 簡體轉繁體，並換成台灣用詞（软件 → 軟體）
    return lambda text: str(converter.convert(text))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="建立 english-lens 查字用的 SQLite 字典")
    parser.add_argument("--ecdict", type=Path, required=True, help="ECDICT 的 ecdict.csv")
    parser.add_argument("--toeic", type=Path, help="toeic-app 資料夾（只讀）")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    print(build(args.ecdict, args.toeic, args.out, _opencc_converter()))
