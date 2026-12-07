from pathlib import Path

import numpy as np
from PIL import Image

from elens_ml.charset import decode
from elens_ml.data import IMAGE_HEIGHT, PAD_VALUE, load_dataset, load_datasets, prepare_image
from elens_ml.synth.corpus import TextSampler
from elens_ml.synth.dataset import generate


def test_prepare_image_pads_narrow_images_on_the_right() -> None:
    image = Image.new("L", (40, 32), 0)
    canvas = prepare_image(image, width=100)
    assert canvas.shape == (IMAGE_HEIGHT, 100)
    assert (canvas[:, :40] == 0).all()
    assert (canvas[:, 40:] == PAD_VALUE).all()


def test_prepare_image_squeezes_wide_images() -> None:
    canvas = prepare_image(Image.new("L", (900, 64), 0), width=100)
    assert canvas.shape == (IMAGE_HEIGHT, 100)
    assert (canvas == 0).all()


def test_load_dataset_shapes_and_labels(tmp_path: Path, fonts: list[Path]) -> None:
    sampler = TextSampler(["Short lines of text for the loader test."], max_len=20)
    generate(tmp_path, 6, fonts=fonts, sampler=sampler, seed=1)
    dataset = load_dataset(tmp_path, width=256)

    assert dataset.images.shape == (6, IMAGE_HEIGHT, 256, 1)
    assert dataset.images.dtype == np.uint8
    assert dataset.labels.shape[0] == 6
    for row, text in zip(dataset.labels, dataset.texts, strict=True):
        assert decode(row.tolist()) == text  # 補齊用的 0 會被略過


def test_load_datasets_concatenates_and_pads_labels(tmp_path: Path, fonts: list[Path]) -> None:
    short = TextSampler(["Tiny text."], min_len=3, max_len=5)
    long = TextSampler(["A noticeably longer sentence for padding."], min_len=30, max_len=40)
    generate(tmp_path / "a", 3, fonts=fonts, sampler=short, seed=1)
    generate(tmp_path / "b", 2, fonts=fonts, sampler=long, seed=2)
    dataset = load_datasets([tmp_path / "a", tmp_path / "b"], width=256)

    assert dataset.images.shape == (5, IMAGE_HEIGHT, 256, 1)
    assert len(dataset.texts) == 5
    for row, text in zip(dataset.labels, dataset.texts, strict=True):
        assert decode(row.tolist()) == text
