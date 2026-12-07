from collections.abc import Callable, Sequence

import pytest
from PIL import Image, ImageDraw, ImageFont

# 每一段是一串行；段與段之間空得比較開
PageMaker = Callable[[Sequence[Sequence[str]]], Image.Image]


@pytest.fixture
def make_page() -> PageMaker:
    """畫一張白底黑字的假書頁；用 Pillow 內建字型，不依賴作業系統的字型檔。"""
    font = ImageFont.load_default(size=28)

    def make(paragraphs: Sequence[Sequence[str]]) -> Image.Image:
        page = Image.new("L", (900, 120 + 60 * sum(len(p) + 1 for p in paragraphs)), 255)
        draw = ImageDraw.Draw(page)
        y = 60
        for paragraph in paragraphs:
            for line in paragraph:
                draw.text((60, y), line, fill=0, font=font)
                y += 45
            y += 50  # 段落間距
        return page

    return make
