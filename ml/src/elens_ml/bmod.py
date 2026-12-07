"""B-MOD（Brno Mobile OCR Dataset）：真實手機照片的文字行，抽樣後轉成 elens-ml 的資料夾格式。

資料集：Kišš, Hradiš, Kodym. Brno Mobile OCR Dataset. ICDAR 2019.
下載的 `b-mod_lines.zip` 內含已切好的文字行圖片（`lines/*.jpg`）與清單檔
（`train.easy`、`valid.medium` 等，每行是「檔名 空白 正確文字」）。
這裡只解壓縮抽到的圖片，不必把 50 萬張全部解開。
"""

from __future__ import annotations

import csv
import random
import zipfile
from collections.abc import Iterable, Sequence
from pathlib import Path

from elens_ml.charset import is_supported, normalize
from elens_ml.synth.dataset import LABELS_FILE, read_labels

ZIP_NAME = "b-mod_lines.zip"
# 模型把寬度縮成 1/4 當時間步（512 寬 → 128 步），CTC 需要「字數＋連續重複字數」不超過時間步，
# 太長的行訓練時會算不出 loss，所以訓練集預設只取 90 字以內的行
DEFAULT_MAX_CHARS = 90


def read_list(list_path: Path, max_chars: int | None = None) -> list[tuple[str, str]]:
    """讀清單檔，回傳 (檔名, 正規化後的文字)；略過空白、含不支援字元、或超過 max_chars 的行。"""
    rows: list[tuple[str, str]] = []
    for line in list_path.read_text(encoding="utf-8").splitlines():
        name, _, raw = line.partition(" ")
        text = normalize(raw)
        if not text or not is_supported(text):
            continue
        if max_chars is not None and len(text) > max_chars:
            continue
        rows.append((name, text))
    return rows


def excluded_texts(directories: Iterable[Path]) -> set[str]:
    """其他資料夾已經用到的文字。同一頁論文被拍了好幾張照片，用文字排除才不會換張照片又出現。"""
    texts: set[str] = set()
    for directory in directories:
        texts.update(text for _, text in read_labels(directory / LABELS_FILE))
    return texts


def sample_rows(
    rows: Sequence[tuple[str, str]],
    count: int,
    seed: int,
    exclude: set[str] | None = None,
) -> list[tuple[str, str]]:
    if count < 1:
        raise ValueError("count 至少要 1")
    candidates = [row for row in rows if not exclude or row[1] not in exclude]
    # 抽樣只求可重現，不涉及安全
    return random.Random(seed).sample(candidates, min(count, len(candidates)))  # noqa: S311


def write_set(
    zip_path: Path,
    rows: Sequence[tuple[str, str]],
    out_dir: Path,
    source: str,
) -> Path:
    """從 zip 解出抽到的圖片，寫成和合成資料相同格式的 labels.tsv。"""
    out_dir.mkdir(parents=True, exist_ok=True)
    labels_path = out_dir / LABELS_FILE
    with zipfile.ZipFile(zip_path) as archive:
        members = {Path(member).name: member for member in archive.namelist()}
        with labels_path.open("w", encoding="utf-8", newline="") as labels_file:
            writer = csv.writer(labels_file, delimiter="\t")
            writer.writerow(["file", "text", "source"])
            for name, text in rows:
                if name not in members:
                    raise ValueError(f"zip 裡找不到 {name}")
                (out_dir / name).write_bytes(archive.read(members[name]))
                writer.writerow([name, text, source])
    return labels_path


def build_set(
    root: Path,
    list_name: str,
    count: int,
    out_dir: Path,
    *,
    seed: int = 0,
    max_chars: int | None = None,
    exclude_dirs: Sequence[Path] = (),
) -> int:
    """從 root/list_name（例如 valid.easy）抽 count 行到 out_dir，回傳實際行數。"""
    rows = read_list(root / list_name, max_chars)
    picked = sample_rows(rows, count, seed, excluded_texts(exclude_dirs))
    write_set(root / ZIP_NAME, picked, out_dir, f"bmod-{list_name}")
    return len(picked)
