"""找出本機可用的英文字型。"""

from __future__ import annotations

import os
from collections.abc import Sequence
from pathlib import Path

# Windows 內建的常見內文字型：無襯線、襯線、等寬都有，模擬書本與講義
DEFAULT_FONT_FILES: tuple[str, ...] = (
    "arial.ttf", "arialbd.ttf", "ariali.ttf",
    "times.ttf", "timesbd.ttf", "timesi.ttf",
    "georgia.ttf", "georgiab.ttf",
    "calibri.ttf", "calibrib.ttf",
    "cambria.ttc",
    "verdana.ttf", "tahoma.ttf", "trebuc.ttf", "segoeui.ttf",
    "pala.ttf", "BOOKOS.TTF", "GARA.TTF", "CENTURY.TTF",
    "constan.ttf", "corbel.ttf", "Candara.ttf",
    "cour.ttf",
)  # fmt: skip


def default_font_dir() -> Path:
    return Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"


def find_fonts(font_dir: Path, names: Sequence[str] = DEFAULT_FONT_FILES) -> list[Path]:
    """回傳 `font_dir` 裡存在的字型檔；一個都沒有就報錯。"""
    found = [font_dir / name for name in names if (font_dir / name).is_file()]
    if not found:
        raise FileNotFoundError(f"在 {font_dir} 找不到任何預設字型")
    return found
