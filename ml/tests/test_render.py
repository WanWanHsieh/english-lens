import random
from pathlib import Path

import numpy as np

from elens_ml.synth.render import RenderConfig, render_line


def test_render_has_fixed_height_and_visible_text(fonts: list[Path]) -> None:
    rng = random.Random(0)
    for font in fonts:
        image = render_line("Hello, world 42", font, rng)
        pixels = np.asarray(image)
        assert image.mode == "L"
        assert image.height == 32
        assert image.width > image.height  # 一行字應該是橫長的
        assert int(pixels.max()) - int(pixels.min()) > 60, font.name


def test_render_is_reproducible(fonts: list[Path]) -> None:
    first = render_line("same seed", fonts[0], random.Random(5))
    second = render_line("same seed", fonts[0], random.Random(5))
    assert first.tobytes() == second.tobytes()


def test_custom_height_without_augment(fonts: list[Path]) -> None:
    config = RenderConfig(height=48, augment=False)
    image = render_line("clean", fonts[0], random.Random(0), config)
    assert image.height == 48


def test_neighbors_curve_and_show_through_keep_height(fonts: list[Path]) -> None:
    config = RenderConfig(neighbor_prob=1.0, show_through_prob=1.0)
    rng = random.Random(8)
    for _ in range(30):
        image = render_line("Main line", fonts[0], rng, config, distractor="Other words here")
        assert image.height == 32


def test_neighbor_lines_add_ink_outside_the_text_band(fonts: list[Path]) -> None:
    """夾到鄰行時，上下邊緣也會出現深色筆畫；沒有鄰行時邊緣應該是空白的。"""
    plain = RenderConfig(augment=False)
    with_neighbors = RenderConfig(
        neighbor_prob=1.0,
        show_through_prob=0.0,
        max_rotation_deg=0.0,
        max_shear=0.0,
        max_curve_ratio=0.0,
        max_blur_radius=0.3,
        max_noise_std=2.0,
    )
    clean = np.asarray(render_line("Main line", fonts[0], random.Random(1), plain))
    assert clean[0].min() > 150 and clean[-1].min() > 150

    found = False
    for seed in range(10):
        image = render_line("Main line", fonts[0], random.Random(seed), with_neighbors, "Bgjpqy")
        edges = np.asarray(image)[[0, 1, -2, -1]]
        found = found or bool(edges.min() < 120)
    assert found
