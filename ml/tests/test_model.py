import keras
import numpy as np
import pytest

from elens_ml.charset import NUM_CLASSES, encode
from elens_ml.model import WIDTH_DOWNSAMPLE, build_crnn, ctc_loss


@pytest.fixture(scope="module")
def model() -> keras.Model:
    return build_crnn(lstm_units=16)


@pytest.mark.parametrize("width", [128, 300])
def test_output_shape_follows_input_width(model: keras.Model, width: int) -> None:
    images = np.full((2, 32, width, 1), 255, dtype=np.uint8)
    logits = model.predict(images, verbose=0)
    assert logits.shape == (2, width // WIDTH_DOWNSAMPLE, NUM_CLASSES)


def test_ctc_loss_is_finite_and_ignores_padding() -> None:
    logits = np.random.default_rng(0).normal(size=(2, 32, NUM_CLASSES)).astype(np.float32)
    labels = np.zeros((2, 10), dtype=np.int32)
    labels[0, :5] = encode("hello")
    labels[1, :3] = encode("cat")
    loss = np.asarray(ctc_loss(labels, logits))

    assert loss.shape == (2,)
    assert np.isfinite(loss).all()

    # 多補幾個 0 不應該改變損失
    wider = np.zeros((2, 20), dtype=np.int32)
    wider[:, :10] = labels
    assert np.allclose(np.asarray(ctc_loss(wider, logits)), loss)


def test_model_can_overfit_a_tiny_batch() -> None:
    """煙霧測試：同一小批資料反覆訓練，損失要明顯下降，代表整條管線接得起來。"""
    keras.utils.set_random_seed(0)
    model = build_crnn(lstm_units=16, dropout=0.0)
    model.compile(optimizer=keras.optimizers.Adam(3e-3), loss=ctc_loss)
    rng = np.random.default_rng(0)
    images = rng.integers(0, 256, size=(4, 32, 128, 1), dtype=np.uint8)
    labels = np.zeros((4, 4), dtype=np.int32)
    for i, word in enumerate(["ab", "cd", "efg", "hij"]):
        labels[i, : len(word)] = encode(word)

    history = model.fit(images, labels, epochs=30, batch_size=4, verbose=0)
    losses = history.history["loss"]
    assert losses[-1] < losses[0] * 0.5
