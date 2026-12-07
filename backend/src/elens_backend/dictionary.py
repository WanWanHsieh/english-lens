"""查字：讀建好的 SQLite 字典（ECDICT＋toeic-app），回傳音標、KK 與中文意思。"""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from dataclasses import dataclass
from pathlib import Path

DEFAULT_DICTIONARY = Path(__file__).parent / "resources" / "dictionary.sqlite"
MAX_WORD_LENGTH = 40

_WORD = re.compile(r"[a-z][a-z'-]*")
_QUOTES = str.maketrans({"’": "'", "‘": "'", "ʼ": "'"})


@dataclass(frozen=True)
class LookupResult:
    word: str  # 整理過的查詢字（小寫、去標點）
    lemma: str  # 實際查到的字；went 會是 go
    ipa: str | None
    ipa_accent: str  # "uk" 或 "us"
    kk: str | None
    kk_approx: bool
    meanings: list[str]
    source: str


def normalize_query(raw: str) -> str | None:
    """點到的字可能帶標點或引號（"Hello," → hello）；整理不出英文字就回傳 None。"""
    text = raw.translate(_QUOTES).strip().lower()
    # 頭尾只去掉標點；數字和非英文字母留著，讓下面判定查不到（3rd 不會變成 rd、café 不會變成 caf）
    text = re.sub(r"^[\W_]+|[\W_]+$", "", text)
    if len(text) > MAX_WORD_LENGTH or not _WORD.fullmatch(text):
        return None
    return text


def _candidates(word: str) -> list[str]:
    """所有格先試原字，再試去掉 's（manager's → manager）。"""
    found = [word]
    if word.endswith("'s") and len(word) > 2:
        found.append(word[:-2])
    return found


class Dictionary:
    """唯讀字典。一條連線給所有執行緒共用，用鎖保護。"""

    def __init__(self, path: Path = DEFAULT_DICTIONARY) -> None:
        if not path.is_file():
            raise FileNotFoundError(f"找不到字典檔：{path}")
        uri = f"{path.resolve().as_uri()}?mode=ro"
        self._db = sqlite3.connect(uri, uri=True, check_same_thread=False)
        self._lock = threading.Lock()

    def close(self) -> None:
        self._db.close()

    def _entry(self, word: str) -> tuple[str | None, str, str | None, int, str, str] | None:
        row = self._db.execute(
            "SELECT ipa, ipa_accent, kk, kk_approx, meanings, source FROM entries WHERE word = ?",
            (word,),
        ).fetchone()
        return row  # type: ignore[no-any-return]

    def _lemma_of(self, form: str) -> str | None:
        row = self._db.execute("SELECT lemma FROM forms WHERE form = ?", (form,)).fetchone()
        return str(row[0]) if row else None

    def lookup(self, raw: str) -> LookupResult | None:
        word = normalize_query(raw)
        if word is None:
            return None
        with self._lock:
            for candidate in _candidates(word):
                lemma: str | None = candidate
                row = self._entry(candidate)
                if row is None:
                    lemma = self._lemma_of(candidate)
                    row = self._entry(lemma) if lemma else None
                if row is not None and lemma is not None:
                    ipa, accent, kk, approx, meanings, source = row
                    return LookupResult(
                        word=word,
                        lemma=lemma,
                        ipa=ipa,
                        ipa_accent=accent,
                        kk=kk,
                        kk_approx=bool(approx),
                        meanings=list(json.loads(meanings)),
                        source=source,
                    )
        return None
