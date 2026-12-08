import csv
from pathlib import Path

import pytest

from elens_ml.cli import main


def test_synth_handwritten_all_upper(tmp_path: Path, fonts: list[Path]) -> None:
    out = tmp_path / "hand"
    main(
        [
            "synth",
            "--out",
            str(out),
            "--count",
            "5",
            "--font-set",
            "handwritten",
            "--upper-ratio",
            "1",
        ]
    )
    with (out / "labels.tsv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    assert len(rows) == 5
    assert all(row["text"] == row["text"].upper() for row in rows)


@pytest.mark.parametrize("value", ["1.5", "-0.1"])
def test_synth_rejects_bad_upper_ratio(tmp_path: Path, value: str) -> None:
    with pytest.raises(SystemExit):
        main(["synth", "--out", str(tmp_path), "--upper-ratio", value])
