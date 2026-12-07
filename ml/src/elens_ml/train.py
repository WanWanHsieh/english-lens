"""訓練 CRNN：每個 epoch 結束時算驗證集 CER／WER，並印幾個辨識範例。"""

from __future__ import annotations

import importlib.util
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import keras
import numpy as np

from elens_ml.data import LineDataset, load_datasets
from elens_ml.metrics import character_error_rate, greedy_decode, word_error_rate
from elens_ml.model import build_crnn, ctc_loss


@dataclass(frozen=True)
class TrainConfig:
    train_dirs: tuple[Path, ...]  # 可以混合多個資料夾，例如合成資料＋真實照片
    val_dirs: tuple[Path, ...]
    out_path: Path
    log_dir: Path
    epochs: int = 10
    batch_size: int = 64
    learning_rate: float = 1e-3
    seed: int = 0
    init_from: Path | None = None  # 從既有模型接著訓練（例如試訓練的權重）


class TextMetrics(keras.callbacks.Callback):  # type: ignore[misc]  # keras 沒有型別資訊
    """每個 epoch 用貪婪解碼算 CER／WER，寫進 logs（TensorBoard 和存檔都會用到）。"""

    def __init__(self, dataset: LineDataset, batch_size: int, examples: int = 5) -> None:
        super().__init__()
        self.dataset = dataset
        self.batch_size = batch_size
        self.examples = examples

    def on_epoch_end(self, epoch: int, logs: dict[str, Any] | None = None) -> None:
        predictions = predict_texts(self.model, self.dataset, self.batch_size)
        cer = character_error_rate(self.dataset.texts, predictions)
        wer = word_error_rate(self.dataset.texts, predictions)
        if logs is not None:
            logs["val_cer"] = cer
            logs["val_wer"] = wer
        print(f"\n  val CER {cer:.2%}  WER {wer:.2%}")
        for truth, guess in list(zip(self.dataset.texts, predictions, strict=True))[
            : self.examples
        ]:
            mark = "OK" if truth == guess else "  "
            print(f"  {mark} 正解：{truth!r}\n     辨識：{guess!r}")


def predict_texts(model: keras.Model, dataset: LineDataset, batch_size: int) -> list[str]:
    logits = model.predict(dataset.images, batch_size=batch_size, verbose=0)
    return greedy_decode(np.asarray(logits))


def train(config: TrainConfig) -> dict[str, float]:
    keras.utils.set_random_seed(config.seed)
    train_set = load_datasets(config.train_dirs)
    val_set = load_datasets(config.val_dirs)
    print(f"訓練 {len(train_set.texts)} 筆、驗證 {len(val_set.texts)} 筆")

    if config.init_from is not None:
        model = keras.models.load_model(config.init_from, compile=False)
        print(f"從 {config.init_from} 接著訓練")
    else:
        model = build_crnn()
    model.compile(optimizer=keras.optimizers.Adam(config.learning_rate), loss=ctc_loss)

    config.out_path.parent.mkdir(parents=True, exist_ok=True)
    config.log_dir.mkdir(parents=True, exist_ok=True)
    callbacks: list[keras.callbacks.Callback] = [
        # TextMetrics 要排第一個，後面的 callback 才看得到 val_cer
        TextMetrics(val_set, config.batch_size),
        # 每個 epoch 的 loss／CER 一律存成 CSV，不依賴 TensorBoard 也能畫曲線
        keras.callbacks.CSVLogger(str(config.log_dir / "history.csv")),
    ]
    if importlib.util.find_spec("tensorboard") is not None:
        callbacks.append(keras.callbacks.TensorBoard(log_dir=str(config.log_dir)))
    else:
        print("沒有安裝 TensorBoard，略過 TensorBoard 紀錄（曲線仍會寫進 history.csv）")
    callbacks += [
        keras.callbacks.ModelCheckpoint(
            str(config.out_path), monitor="val_cer", mode="min", save_best_only=True
        ),
        keras.callbacks.ReduceLROnPlateau(monitor="val_loss", factor=0.5, patience=2),
        keras.callbacks.EarlyStopping(
            monitor="val_cer", mode="min", patience=5, restore_best_weights=True
        ),
    ]
    history = model.fit(
        train_set.images,
        train_set.labels,
        validation_data=(val_set.images, val_set.labels),
        epochs=config.epochs,
        batch_size=config.batch_size,
        callbacks=callbacks,
        verbose=2,
    )

    best = int(np.argmin(history.history["val_cer"]))
    summary = {
        "best_epoch": best + 1,
        "val_cer": float(history.history["val_cer"][best]),
        "val_wer": float(history.history["val_wer"][best]),
        "val_loss": float(history.history["val_loss"][best]),
        "train_samples": len(train_set.texts),
        "val_samples": len(val_set.texts),
    }
    summary_path = config.out_path.with_suffix(".json")
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"最佳 epoch {summary['best_epoch']}：val CER {summary['val_cer']:.2%}")
    return summary
