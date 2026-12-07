from pathlib import Path

import pytest

from elens_ml.synth.fonts import default_font_dir, find_fonts


@pytest.fixture(scope="session")
def fonts() -> list[Path]:
    try:
        return find_fonts(default_font_dir())
    except FileNotFoundError:
        pytest.skip("這台機器沒有預設字型（例如 Linux CI），略過需要繪圖的測試")
