"""組出要上傳到 Hugging Face Space 的資料夾（後端程式＋模型）。

用法：
    uv run python deploy/build_hf_space.py --out D:/english-lens/hf-space \
        --translate-model D:/english-lens/models/opus-mt-en-zh-ct2 \
        --detect-model D:/english-lens/models/ppocrv3-det

--kind gradio（預設）：免費的 Gradio SDK Space，FastAPI 掛在 Gradio 底下（deploy/hf-space-gradio）。
--kind docker：Docker SDK Space（要付費，deploy/hf-space）。
Gradio 的 sdk_version 沿用 --out 裡 Space 原本 README.md 寫的版本，或用 --sdk-version 指定。

--out 可以是 Space 的 git clone：.git 會保留，其他內容整個換成這次產生的。
為了不誤刪別的資料夾，--out 必須是空的、不存在，或是之前由這個腳本產生的（有標記檔）。
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = {"docker": ROOT / "deploy" / "hf-space", "gradio": ROOT / "deploy" / "hf-space-gradio"}
MARKER = ".elens-hf-space"
KEEP = {".git", MARKER}
# 新建的 Space clone 下來就有這兩個檔，反正會被換成範本，不算「別的檔案」
SPACE_DEFAULTS = {"README.md", ".gitattributes"}

DETECT_FILE = "text_detection_en_ppocrv3_2023may.onnx"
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


def _existing_sdk_version(out: Path) -> str | None:
    readme = out / "README.md"
    if not readme.is_file():
        return None
    match = re.search(r"^sdk_version:\s*(\S+)\s*$", readme.read_text(encoding="utf-8"), re.M)
    return match.group(1).strip("\"'") if match else None


def build(
    out: Path,
    model: Path,
    translate_model: Path,
    detect_model: Path,
    *,
    kind: str = "gradio",
    sdk_version: str | None = None,
) -> None:
    template = TEMPLATES[kind]
    if kind == "gradio":
        sdk_version = sdk_version or _existing_sdk_version(out)
        if not sdk_version or not re.fullmatch(r"[0-9][0-9A-Za-z.+-]*", sdk_version):
            sys.exit("請用 --sdk-version 指定 Gradio 版本（或先把 Space clone 到 --out）")
    if not model.is_file():
        sys.exit(f"找不到 CRNN 模型：{model}")
    missing = [name for name in TRANSLATE_FILES if not (translate_model / name).is_file()]
    if missing:
        sys.exit(f"翻譯模型缺少 {', '.join(missing)}：{translate_model}")
    missing = [name for name in (DETECT_FILE, "LICENSE") if not (detect_model / name).is_file()]
    if missing:  # Apache-2.0 轉散布要附授權全文
        sys.exit(f"文字偵測模型缺少 {', '.join(missing)}：{detect_model}")
    _check_out_dir(out)
    out.mkdir(parents=True, exist_ok=True)
    _clear(out)

    for entry in template.iterdir():
        shutil.copy2(entry, out / entry.name)
    if kind == "gradio":
        readme = out / "README.md"
        text = readme.read_text(encoding="utf-8").replace("{{SDK_VERSION}}", str(sdk_version))
        readme.write_text(text, encoding="utf-8")
    else:  # Docker 版用 uv sync 安裝，需要 workspace 設定與 lock 檔
        for name in ("pyproject.toml", "uv.lock"):
            shutil.copy2(ROOT / name, out / name)
    for package in ("ml", "backend"):
        (out / package).mkdir()
        shutil.copy2(ROOT / package / "pyproject.toml", out / package / "pyproject.toml")
        shutil.copytree(ROOT / package / "src", out / package / "src", ignore=_ignore)
    (out / "models").mkdir()
    shutil.copy2(model, out / "models" / "crnn-hand2.keras")
    target = out / "models" / "opus-mt-en-zh-ct2"
    target.mkdir()
    for name in (*TRANSLATE_FILES, "README.md"):
        if (translate_model / name).is_file():
            shutil.copy2(translate_model / name, target / name)
    target = out / "models" / "ppocrv3-det"
    target.mkdir()
    for name in (DETECT_FILE, "LICENSE"):
        shutil.copy2(detect_model / name, target / name)
    (out / MARKER).write_text("由 deploy/build_hf_space.py 產生\n", encoding="utf-8")

    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file() and ".git" not in p.parts)
    print(f"已產生 {out}（{size / 1024 / 1024:.0f} MB）")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--model", type=Path, default=ROOT / "models" / "crnn-hand2.keras")
    parser.add_argument(
        "--translate-model", type=Path, default=ROOT / "models" / "opus-mt-en-zh-ct2"
    )
    parser.add_argument("--detect-model", type=Path, default=ROOT / "models" / "ppocrv3-det")
    parser.add_argument("--kind", choices=sorted(TEMPLATES), default="gradio")
    parser.add_argument("--sdk-version", help="Gradio 版本，例如 5.49.1")
    args = parser.parse_args()
    build(
        args.out.resolve(),
        args.model.resolve(),
        args.translate_model.resolve(),
        args.detect_model.resolve(),
        kind=args.kind,
        sdk_version=args.sdk_version,
    )


if __name__ == "__main__":
    main()
