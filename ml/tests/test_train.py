import json
from pathlib import Path

from elens_ml.synth.corpus import TextSampler
from elens_ml.synth.dataset import generate
from elens_ml.train import TrainConfig, train


def test_train_one_epoch_writes_model_history_and_summary(
    tmp_path: Path, fonts: list[Path]
) -> None:
    sampler = TextSampler(["Small smoke test for the training loop."], max_len=12)
    generate(tmp_path / "train", 8, fonts=fonts, sampler=sampler, seed=1)
    generate(tmp_path / "val", 4, fonts=fonts, sampler=sampler, seed=2)
    out = tmp_path / "model.keras"

    summary = train(
        TrainConfig(
            train_dirs=(tmp_path / "train",),
            val_dirs=(tmp_path / "val",),
            out_path=out,
            log_dir=tmp_path / "logs",
            epochs=1,
            batch_size=4,
        )
    )

    assert out.is_file()
    assert summary["val_cer"] >= 0.0
    history = (tmp_path / "logs" / "history.csv").read_text(encoding="utf-8")
    assert "val_cer" in history.splitlines()[0]
    assert json.loads(out.with_suffix(".json").read_text(encoding="utf-8")) == summary
