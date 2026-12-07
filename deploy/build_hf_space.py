"""組出要上傳到 Hugging Face Space 的資料夾（後端程式＋模型）。

用法：
    uv run python deploy/build_hf_space.py --out D:/english-lens/hf-space \
        --translate-model D:/english-lens/models/opus-mt-en-zh-ct2

--out 可以是 Space 的 git clone：.git 會保留，其他內容整個換成這次產生的。
為了不誤刪別的資料夾，--out 必須是空的、不存在，或是之前由這個腳本產生的（有標記檔）。
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "deploy" / "hf-space"
MARKER = ".elens-hf-space"
KEEP = {".git", MARKER}
# 新建的 Space clone 下來就有這兩個檔，反正會被換成範本，不算「別的檔案」
SPACE_DEFAULTS = {"README.md", ".gitattributes"}

TRANSLATE_FILES = (
    "config.json",
    "model.bin",
    "shared_vocabulary.json",
    "source.spm",
    "target.spm",
)


def _ignore(_dir: str, names: list[str]) -> set[str]:
    return {n for n in names if n in {"__pycache__", ".pytest_cache", ".mypy_cache"}}


def _check_out_dir(out: Path) -> None:
    if not out.exists():
        return
    if not out.is_dir():
        sys.exit(f"--out 不是資料夾：{out}")
    others = [p.name for p in out.iterdir() if p.name not in KEEP | SPACE_DEFAULTS]
    if others and not (out / MARKER).exists():
        sys.exit(f"{out} 裡已有其他檔案，又不是這個腳本產生的，為了安全不覆蓋")


def _clear(out: Path) -> None:
    for entry in out.iterdir():
        if entry.name in KEEP:
            continue
        if entry.is_dir():
            shutil.rmtree(entry)
        else:
            entry.unlink()


def build(out: Path, model: Path, translate_model: Path) -> None:
    if not model.is_file():
        sys.exit(f"找不到 CRNN 模型：{model}")
    missing = [name for name in TRANSLATE_FILES if not (translate_model / name).is_file()]
    if missing:
        sys.exit(f"翻譯模型缺少 {', '.join(missing)}：{translate_model}")
    _check_out_dir(out)
    out.mkdir(parents=True, exist_ok=True)
    _clear(out)

    for name in ("Dockerfile", "README.md", ".gitattributes"):
        shutil.copy2(TEMPLATE / name, out / name)
    for name in ("pyproject.toml", "uv.lock"):
        shutil.copy2(ROOT / name, out / name)
    for package in ("ml", "backend"):
        (out / package).mkdir()
        shutil.copy2(ROOT / package / "pyproject.toml", out / package / "pyproject.toml")
        shutil.copytree(ROOT / package / "src", out / package / "src", ignore=_ignore)
    (out / "models").mkdir()
    shutil.copy2(model, out / "models" / "crnn-bmod.keras")
    target = out / "models" / "opus-mt-en-zh-ct2"
    target.mkdir()
    for name in (*TRANSLATE_FILES, "README.md"):
        if (translate_model / name).is_file():
            shutil.copy2(translate_model / name, target / name)
    (out / MARKER).write_text("由 deploy/build_hf_space.py 產生\n", encoding="utf-8")

    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file() and ".git" not in p.parts)
    print(f"已產生 {out}（{size / 1024 / 1024:.0f} MB）")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--model", type=Path, default=ROOT / "models" / "crnn-bmod.keras")
    parser.add_argument(
        "--translate-model", type=Path, default=ROOT / "models" / "opus-mt-en-zh-ct2"
    )
    args = parser.parse_args()
    build(args.out.resolve(), args.model.resolve(), args.translate_model.resolve())


if __name__ == "__main__":
    main()
