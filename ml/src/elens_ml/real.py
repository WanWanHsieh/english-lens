"""把真實照片切成一行一張圖，並用 Tesseract 產生「草稿答案」讓人修正。

流程：照片 → Tesseract 版面分析找出每一行的位置與文字 → 切圖 → labels.tsv（草稿）＋ review.html。
草稿只是省打字用；人工修正後才能拿來評估，否則會偏袒 Tesseract。
"""

from __future__ import annotations

import csv
import html
import io
import json
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps

from elens_ml.charset import normalize
from elens_ml.synth.dataset import LABELS_FILE

PHOTO_SUFFIXES = (".jpg", ".jpeg", ".png")
REVIEW_FILE = "review.html"
_LINE_LEVEL = 4
_WORD_LEVEL = 5
_MIN_LINE_HEIGHT = 8  # 太矮的多半是雜點或表格線


@dataclass(frozen=True)
class DetectedLine:
    left: int
    top: int
    width: int
    height: int
    text: str


def parse_tesseract_tsv(tsv: str) -> list[DetectedLine]:
    """解析 `tesseract ... tsv` 的輸出：level 4 是行的外框，level 5 是行內的單字。"""
    boxes: dict[tuple[int, int, int], tuple[int, int, int, int]] = {}
    words: dict[tuple[int, int, int], list[str]] = {}
    for row in csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE):
        key = (int(row["block_num"]), int(row["par_num"]), int(row["line_num"]))
        level = int(row["level"])
        if level == _LINE_LEVEL:
            boxes[key] = (
                int(row["left"]),
                int(row["top"]),
                int(row["width"]),
                int(row["height"]),
            )
        elif level == _WORD_LEVEL and (row.get("text") or "").strip():
            words.setdefault(key, []).append(row["text"])

    lines: list[DetectedLine] = []
    for key, (left, top, width, height) in boxes.items():
        text = normalize(" ".join(words.get(key, [])))
        if text and height >= _MIN_LINE_HEIGHT:
            lines.append(DetectedLine(left, top, width, height, text))
    return lines


def crop_line(page: Image.Image, line: DetectedLine, pad_ratio: float = 0.2) -> Image.Image:
    """依外框切出一行，上下左右各多留一點邊（以行高的比例），避免切掉字母的上下緣。"""
    pad = max(2, round(line.height * pad_ratio))
    box = (
        max(0, line.left - pad),
        max(0, line.top - pad),
        min(page.width, line.left + line.width + pad),
        min(page.height, line.top + line.height + pad),
    )
    return page.crop(box)


def detect_lines(photo: Path, tesseract: Path) -> tuple[Image.Image, list[DetectedLine]]:
    """讀照片（依 EXIF 轉正）→ 灰階 → 交給 Tesseract 做整頁版面分析。"""
    with Image.open(photo) as opened:
        page = ImageOps.exif_transpose(opened).convert("L")
    buffer = io.BytesIO()
    page.save(buffer, format="PNG")
    result = subprocess.run(  # noqa: S603  執行檔路徑由本程式決定，不含使用者輸入
        [str(tesseract), "stdin", "stdout", "--psm", "3", "-l", "eng", "tsv"],
        input=buffer.getvalue(),
        capture_output=True,
        check=True,
    )
    return page, parse_tesseract_tsv(result.stdout.decode("utf-8"))


def extract_lines(photos_dir: Path, out_dir: Path, tesseract: Path, *, force: bool = False) -> int:
    """處理資料夾裡所有照片，回傳切出幾行。

    labels.tsv 可能已經人工校對過，預設不覆蓋；確定要重新產生草稿才用 force=True。
    """
    if (out_dir / LABELS_FILE).exists() and not force:
        raise FileExistsError(
            f"{out_dir / LABELS_FILE} 已存在（可能已人工校對），要覆蓋請加 --force"
        )
    photos = sorted(p for p in photos_dir.iterdir() if p.suffix.lower() in PHOTO_SUFFIXES)
    if not photos:
        raise ValueError(f"{photos_dir} 沒有 JPG／PNG 照片")

    out_dir.mkdir(parents=True, exist_ok=True)
    rows: list[tuple[str, str, str]] = []
    for photo in photos:
        page, lines = detect_lines(photo, tesseract)
        for index, line in enumerate(lines):
            name = f"{photo.stem}_{index:03d}.png"
            crop_line(page, line).save(out_dir / name)
            rows.append((name, line.text, photo.name))

    with (out_dir / LABELS_FILE).open("w", encoding="utf-8", newline="") as labels:
        writer = csv.writer(labels, delimiter="\t")
        writer.writerow(["file", "text", "source"])
        writer.writerows(rows)
    write_review_page(out_dir, rows)
    return len(rows)


def write_review_page(out_dir: Path, rows: Sequence[tuple[str, str, str]]) -> Path:
    """產生校對頁：每行顯示切出的圖和可編輯的草稿，按鈕下載修正後的 labels.tsv。"""
    items = "\n".join(
        f'<li><img src="{html.escape(name)}" alt=""><label>'
        f'<input data-file="{html.escape(name)}" data-source="{html.escape(source)}" '
        f'value="{html.escape(text)}"><span class="skip"><input type="checkbox"> 不要這行'
        f"</span></label></li>"
        for name, text, source in rows
    )
    # 先換固定的表頭，再放各行內容：辨識文字剛好含 __HEADER__ 也不會被替換
    page = _REVIEW_TEMPLATE.replace("__HEADER__", json.dumps("file\ttext\tsource")).replace(
        "__ITEMS__", items
    )
    path = out_dir / REVIEW_FILE
    path.write_text(page, encoding="utf-8")
    return path


_REVIEW_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-Hant"><head><meta charset="utf-8"><title>校對真實照片的文字</title>
<style>
body { font-family: system-ui, sans-serif; max-width: 960px; margin: 2rem auto; padding: 0 1rem; }
ol { padding-left: 2rem; } li { margin-bottom: 1.25rem; }
img { display: block; max-width: 100%; border: 1px solid #ccc; margin-bottom: .4rem; }
input:not([type]) { width: 100%; font: 18px ui-monospace, monospace; padding: .3rem; }
.skip { font-size: 14px; color: #666; } .bar { position: sticky; top: 0; background: #fff;
  padding: .75rem 0; border-bottom: 1px solid #ddd; }
</style></head><body>
<div class="bar"><b>逐行對照圖片修正文字</b>（草稿是 Tesseract 的結果，可能有錯）
<button id="save">下載 labels.tsv</button></div>
<ol>
__ITEMS__
</ol>
<script>
document.getElementById("save").onclick = () => {
  const lines = [__HEADER__];
  document.querySelectorAll("li").forEach((li) => {
    const input = li.querySelector("input[data-file]");
    if (li.querySelector("input[type=checkbox]").checked) return;
    const text = input.value.replace(/\\s+/g, " ").trim();
    // 和 Python csv 模組相同的規則：含雙引號的欄位用雙引號包起來，內部雙引號重複一次
    const field = text.includes('"') ? '"' + text.replaceAll('"', '""') + '"' : text;
    if (text) lines.push([input.dataset.file, field, input.dataset.source].join("\\t"));
  });
  const blob = new Blob([lines.join("\\n") + "\\n"], { type: "text/tab-separated-values" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = "labels.tsv";
  link.click();
};
</script></body></html>
"""
