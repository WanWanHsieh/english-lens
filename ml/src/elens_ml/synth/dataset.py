"""批次產生合成文字圖片，輸出 PNG 與 labels.tsv。"""

from __future__ import annotations

import csv
import random
from collections.abc import Sequence
from pathlib import Path

from PIL import Image

from elens_ml.synth.corpus import TextSampler
from elens_ml.synth.render import RenderConfig, render_line

LABELS_FILE = "labels.tsv"
PREVIEW_FILE = "preview.png"


def generate(
    out_dir: Path,
    count: int,
    *,
    fonts: Sequence[Path],
    sampler: TextSampler,
    seed: int = 0,
    config: RenderConfig | None = None,
) -> Path:
    """產生 `count` 張圖片，回傳 labels.tsv 的路徑。同一個 seed 會得到同一批資料。"""
    if count < 1:
        raise ValueError("count 至少要 1")
    if not fonts:
        raise ValueError("fonts 不能是空的")

    out_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    labels_path = out_dir / LABELS_FILE
    with labels_path.open("w", encoding="utf-8", newline="") as labels_file:
        writer = csv.writer(labels_file, delimiter="\t")
        writer.writerow(["file", "text", "font"])
        for index in range(count):
            text = sampler.sample(rng)
            distractor = sampler.sample(rng)  # 只當干擾，不是答案
            font = rng.choice(fonts)
            name = f"{index:06d}.png"
            render_line(text, font, rng, config, distractor).save(out_dir / name)
            writer.writerow([name, text, font.name])
    return labels_path


def read_labels(labels_path: Path) -> list[tuple[str, str]]:
    """讀回 (檔名, 正確文字) 清單。"""
    with labels_path.open(encoding="utf-8", newline="") as labels_file:
        reader = csv.DictReader(labels_file, delimiter="\t")
        return [(row["file"], row["text"]) for row in reader]


def make_preview(out_dir: Path, limit: int = 24, gap: int = 6) -> Path:
    """把前幾張圖由上往下拼成一張，方便目視檢查資料品質。"""
    rows = read_labels(out_dir / LABELS_FILE)[:limit]
    images: list[Image.Image] = []
    for name, _ in rows:
        with Image.open(out_dir / name) as opened:
            images.append(opened.convert("L"))
    width = max(line.width for line in images)
    height = sum(line.height for line in images) + gap * (len(images) - 1)
    sheet = Image.new("L", (width, height), 255)
    top = 0
    for line in images:
        sheet.paste(line, (0, top))
        top += line.height + gap
    preview_path = out_dir / PREVIEW_FILE
    sheet.save(preview_path)
    return preview_path
