"""CRNN 文字辨識模型：CNN 抽特徵 → 雙向 LSTM 由左到右讀 → 每個時間點輸出字元分數，用 CTC 訓練。"""

from __future__ import annotations

from typing import Any

import keras
from keras import layers, ops

from elens_ml.charset import BLANK_INDEX, NUM_CLASSES
from elens_ml.data import IMAGE_HEIGHT

# CNN 在寬度方向總共縮小 4 倍：寬 512 的圖 → 128 個時間點
WIDTH_DOWNSAMPLE = 4


def _conv_block(x: Any, filters: int, pool: tuple[int, int] | None) -> Any:
    x = layers.Conv2D(filters, 3, padding="same", use_bias=False)(x)
    x = layers.BatchNormalization()(x)
    x = layers.Activation("relu")(x)
    if pool is not None:
        x = layers.MaxPooling2D(pool_size=pool, strides=pool)(x)
    return x


def build_crnn(lstm_units: int = 128, dropout: float = 0.25) -> keras.Model:
    """輸入 (32, 任意寬度, 1) 的 uint8 灰階圖，輸出 (寬度/4, 類別數) 的 logits。

    寬度不固定：訓練時補齊到 512；目前評估也用同樣的 512 寬（太寬會壓窄），之後可改成原寬度送入。
    """
    inputs = keras.Input(shape=(IMAGE_HEIGHT, None, 1), name="image")
    # 前處理放在模型裡：0～255 → 0～1，訓練和推論不會不一致（沿用 fruit-lens ADR 0001）
    x = layers.Rescaling(1.0 / 255)(inputs)

    x = _conv_block(x, 64, (2, 2))  # 16 × W/2
    x = _conv_block(x, 128, (2, 2))  # 8 × W/4
    x = _conv_block(x, 256, None)
    x = _conv_block(x, 256, (2, 1))  # 4 × W/4：之後只縮高度，保留寬度方向的解析度
    x = _conv_block(x, 256, (2, 1))  # 2 × W/4

    # (batch, 2, W/4, 256) → (batch, W/4, 512)：把每一直欄當成一個時間點
    x = layers.Permute((2, 1, 3))(x)
    x = layers.Reshape((-1, 2 * 256))(x)
    x = layers.Dense(256, activation="relu")(x)
    x = layers.Dropout(dropout)(x)

    x = layers.Bidirectional(layers.LSTM(lstm_units, return_sequences=True, dropout=dropout))(x)
    x = layers.Bidirectional(layers.LSTM(lstm_units, return_sequences=True, dropout=dropout))(x)
    logits = layers.Dense(NUM_CLASSES, name="logits")(x)
    return keras.Model(inputs, logits, name="crnn")


def ctc_loss(y_true: Any, y_pred: Any) -> Any:
    """y_true：用 0 補齊的字元索引；y_pred：模型輸出的 logits。"""
    target = ops.cast(y_true, "int32")
    target_length = ops.sum(ops.cast(ops.not_equal(target, BLANK_INDEX), "int32"), axis=-1)
    batch_size, time_steps = ops.shape(y_pred)[0], ops.shape(y_pred)[1]
    output_length = ops.full((batch_size,), time_steps, dtype="int32")
    return ops.ctc_loss(target, y_pred, target_length, output_length, mask_index=BLANK_INDEX)
