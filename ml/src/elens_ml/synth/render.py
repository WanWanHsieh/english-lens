"""把一行文字畫成灰階圖片，並加上模擬手機拍照的干擾。"""

from __future__ import annotations

import io
import random
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

_MIN_CONTRAST = 120  # 背景和文字的灰階差距下限，避免產生人眼也看不清的圖


@dataclass(frozen=True)
class RenderConfig:
    height: int = 32
    font_size_range: tuple[int, int] = (28, 44)
    max_rotation_deg: float = 4.0
    max_shear: float = 0.15
    max_curve_ratio: float = 0.15  # 行彎曲的最大幅度（相對於圖高）
    neighbor_prob: float = 0.35  # 上下夾到鄰行半截字的機率
    show_through_prob: float = 0.15  # 透出背面文字的機率
    max_blur_radius: float = 1.2
    max_noise_std: float = 12.0
    jpeg_quality_range: tuple[int, int] = (30, 95)
    augment: bool = True


def render_line(
    text: str,
    font_path: Path,
    rng: random.Random,
    config: RenderConfig | None = None,
    distractor: str | None = None,
) -> Image.Image:
    """畫出一行文字，回傳高 `config.height`、寬度依比例的灰階圖。

    `distractor` 是另一段文字，用來模擬切圖時夾到的上下行，或從紙背透過來的字；
    它不屬於正確答案，模型要學會忽略它。
    """
    config = config or RenderConfig()
    font = ImageFont.truetype(str(font_path), rng.randint(*config.font_size_range))

    # 用字型的 ascent／descent 決定高度，讓不同文字（有無 g、y 等下伸部）的基線位置一致
    ascent, descent = font.getmetrics()
    line_height = ascent + descent
    with_neighbors = (
        distractor is not None and config.augment and rng.random() < config.neighbor_prob
    )
    pad_x = rng.randint(4, 16)
    # 真實切圖會多留約 20%～40% 行高的上下邊，鄰行的字就是從這裡露出來
    pad_y = round(line_height * rng.uniform(0.2, 0.4)) if with_neighbors else rng.randint(2, 8)
    width = max(1, int(np.ceil(font.getlength(text)))) + 2 * pad_x
    height = line_height + 2 * pad_y

    background = rng.randint(190, 255)
    foreground = rng.randint(0, min(80, background - _MIN_CONTRAST))
    image = Image.new("L", (width, height), background)
    if distractor is not None and config.augment and rng.random() < config.show_through_prob:
        image = _show_through(image, distractor, font, rng, background)

    draw = ImageDraw.Draw(image)
    draw.text((pad_x, pad_y), text, font=font, fill=foreground)
    if with_neighbors and distractor is not None:
        spacing = line_height * rng.uniform(0.95, 1.15)  # 書本常見的行距（以字型行高為單位）
        side = rng.choice(("above", "below", "both"))
        if side in ("above", "both"):
            draw.text((pad_x, round(pad_y - spacing)), distractor, font=font, fill=foreground)
        if side in ("below", "both"):
            draw.text((pad_x, round(pad_y + spacing)), distractor, font=font, fill=foreground)

    if config.augment:
        image = _augment(image, rng, config, background)
    return _resize_to_height(image, config.height)


def _augment(
    image: Image.Image, rng: random.Random, config: RenderConfig, background: int
) -> Image.Image:
    if rng.random() < 0.3:
        image = _shear(image, rng.uniform(-config.max_shear, config.max_shear), background)
    if rng.random() < 0.25:
        image = _curve(
            image, rng.uniform(-config.max_curve_ratio, config.max_curve_ratio), background
        )
    if rng.random() < 0.5:
        angle = rng.uniform(-config.max_rotation_deg, config.max_rotation_deg)
        image = image.rotate(
            angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=background
        )
    if rng.random() < 0.3:
        image = _uneven_light(image, rng)
    if rng.random() < 0.5:
        image = image.filter(ImageFilter.GaussianBlur(rng.uniform(0.3, config.max_blur_radius)))
    if rng.random() < 0.3:
        image = _low_resolution(image, rng)
    if rng.random() < 0.6:
        image = _add_noise(image, rng, rng.uniform(2.0, config.max_noise_std))
    if rng.random() < 0.5:
        image = _jpeg(image, rng.randint(*config.jpeg_quality_range))
    return image


def _shear(image: Image.Image, shear: float, background: int) -> Image.Image:
    """水平剪切，模擬斜體或鏡頭沒有正對紙面。"""
    width, height = image.size
    extra = int(abs(shear) * height)
    offset = -extra if shear > 0 else 0
    return image.transform(
        (width + extra, height),
        Image.Transform.AFFINE,
        (1, shear, offset, 0, 1, 0),
        resample=Image.Resampling.BICUBIC,
        fillcolor=background,
    )


def _curve(image: Image.Image, ratio: float, background: int) -> Image.Image:
    """讓整行呈拋物線彎曲，模擬靠近書脊、紙面拱起的頁面。"""
    pixels = np.asarray(image)
    height, width = pixels.shape
    amplitude = ratio * height
    xs = np.linspace(-1.0, 1.0, width)
    offsets = np.round(amplitude * xs**2).astype(int)
    offsets -= offsets.min()
    curved = np.full((height + int(offsets.max()), width), background, dtype=np.uint8)
    for x in range(width):
        curved[offsets[x] : offsets[x] + height, x] = pixels[:, x]
    return Image.fromarray(curved)


def _show_through(
    image: Image.Image,
    text: str,
    font: ImageFont.FreeTypeFont,
    rng: random.Random,
    background: int,
) -> Image.Image:
    """紙張很薄時，背面的字會左右相反、淡淡地透過來。"""
    mask = Image.new("L", image.size, 0)
    ImageDraw.Draw(mask).text((rng.randint(-20, 10), rng.randint(-6, 6)), text, font=font, fill=255)
    ghost = Image.new("L", image.size, background - rng.randint(15, 35))
    return Image.composite(ghost, image, ImageOps.mirror(mask))


def _uneven_light(image: Image.Image, rng: random.Random) -> Image.Image:
    """左右亮度不均，模擬檯燈或手機陰影。"""
    pixels = np.asarray(image, dtype=np.float32)
    start, end = rng.uniform(0.7, 1.0), rng.uniform(0.7, 1.0)
    gradient = np.linspace(start, end, pixels.shape[1], dtype=np.float32)
    return Image.fromarray(np.clip(pixels * gradient, 0, 255).astype(np.uint8))


def _low_resolution(image: Image.Image, rng: random.Random) -> Image.Image:
    width, height = image.size
    scale = rng.uniform(0.4, 0.8)
    small = image.resize(
        (max(1, int(width * scale)), max(1, int(height * scale))), Image.Resampling.BILINEAR
    )
    return small.resize((width, height), Image.Resampling.BILINEAR)


def _add_noise(image: Image.Image, rng: random.Random, std: float) -> Image.Image:
    noise_rng = np.random.default_rng(rng.getrandbits(32))
    pixels = np.asarray(image, dtype=np.float32)
    noisy = pixels + noise_rng.normal(0.0, std, pixels.shape)
    return Image.fromarray(np.clip(noisy, 0, 255).astype(np.uint8))


def _jpeg(image: Image.Image, quality: int) -> Image.Image:
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=quality)
    buffer.seek(0)
    with Image.open(buffer) as compressed:
        return compressed.convert("L")


def _resize_to_height(image: Image.Image, height: int) -> Image.Image:
    width = max(1, round(image.width * height / image.height))
    return image.resize((width, height), Image.Resampling.BILINEAR)
