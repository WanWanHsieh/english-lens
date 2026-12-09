import io
from collections.abc import Callable, Sequence

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from elens_backend.app import create_app
from elens_backend.engines import Engines
from elens_backend.flatten import find_page, flatten
from elens_backend.segment import segment

PageMaker = Callable[[Sequence[Sequence[str]]], Image.Image]  # 見 conftest.make_page

# 書頁在照片裡的四個角（左上、右上、右下、左下）：往右傾、上窄下寬，像斜斜拍下去
CORNERS = np.array([[260, 140], [1010, 190], [1080, 1150], [180, 1090]], np.float32)


def _photo(page: Image.Image, corners: np.ndarray = CORNERS) -> Image.Image:
    """把書頁透視投影到深色、有雜點的背景（像地毯）上。"""
    rng = np.random.default_rng(0)
    background = rng.integers(20, 90, size=(1300, 1300, 3), dtype=np.uint8)
    pixels = np.asarray(page.convert("RGB"))
    h, w = pixels.shape[:2]
    src = np.array([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]], np.float32)
    matrix = cv2.getPerspectiveTransform(src, corners)
    warped = cv2.warpPerspective(pixels, matrix, (1300, 1300))
    mask = cv2.warpPerspective(np.full((h, w), 255, np.uint8), matrix, (1300, 1300)) > 0
    background[mask] = warped[mask]
    return Image.fromarray(background)


def _gray(image: Image.Image) -> np.ndarray:
    return np.asarray(image.convert("L"), dtype=np.uint8)


def test_find_page_locates_the_corners(make_page: PageMaker) -> None:
    page = find_page(_gray(_photo(make_page([["Hello there", "second line"], ["Next"]]))))
    assert page is not None
    found = np.array(page.corners)
    assert np.abs(found - CORNERS).max() < 15  # 1300 像素的照片，誤差 15 像素以內


def test_flatten_restores_the_page_shape_and_lines(make_page: PageMaker) -> None:
    original = make_page([["Hello there", "second line"], ["Next part"]])  # 900 x 480
    # 和書頁比例相近、輕微透視的四個角：透視校正只能從四邊長度估計長寬比
    corners = np.array([[200, 300], [1100, 340], [1130, 800], [170, 770]], np.float32)
    photo = _photo(original, corners)
    page = find_page(_gray(photo))
    assert page is not None
    flat = flatten(photo, page)
    assert flat.mode == "RGB"
    ratio = flat.width / flat.height
    assert ratio == pytest.approx(original.width / original.height, rel=0.1)
    assert len(segment(_gray(flat)).boxes) == len(segment(_gray(original)).boxes) == 3


@pytest.mark.parametrize("degrees", [0, 20, -30, 44, -44])
def test_find_page_keeps_the_page_upright_up_to_45_degrees(
    make_page: PageMaker, degrees: float
) -> None:
    original = make_page([["Hello there", "second line"], ["Next part"]])  # 900 x 480
    w, h = original.size
    angle = np.deg2rad(degrees)
    rotation = np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]])
    box = (
        np.array([[-w / 2, -h / 2], [w / 2, -h / 2], [w / 2, h / 2], [-w / 2, h / 2]]) * 1.2
    )  # 約佔畫面 37%
    corners = (box @ rotation.T + 650).astype(np.float32)
    photo = _photo(original, corners)
    page = find_page(_gray(photo))
    assert page is not None
    assert np.abs(np.array(page.corners) - corners).max() < 20
    flat = flatten(photo, page)
    assert flat.width > flat.height  # 沒有被轉成側躺


def test_find_page_skips_extremely_skinny_images() -> None:
    assert find_page(np.full((5, 30000), 200, np.uint8)) is None


def test_find_page_ignores_photos_that_are_already_just_the_page(make_page: PageMaker) -> None:
    assert find_page(_gray(make_page([["Only text"]]))) is None


def test_find_page_ignores_brightness_running_off_the_frame() -> None:
    # 亮的範圍佔滿照片三個角、只缺左下一塊三角形（實拍：書頁拍不完整、桌面也很亮）
    gray = np.full((1477, 1108), 220, np.uint8)
    triangle = np.array([[0, 951], [0, 1476], [700, 1476]], np.int32)
    cv2.fillPoly(gray, [triangle], 40)
    assert find_page(gray) is None


def test_find_page_still_flattens_a_page_running_off_one_edge() -> None:
    # 書頁上緣超出畫面：只有兩個角貼在照片角上，仍然拉正
    gray = np.full((1300, 1000), 40, np.uint8)
    page = np.array([[0, 0], [999, 0], [900, 1100], [150, 1150]], np.int32)
    cv2.fillPoly(gray, [page], 220)
    assert find_page(gray) is not None


def test_find_page_gives_up_without_a_bright_page() -> None:
    rng = np.random.default_rng(1)
    assert find_page(rng.integers(0, 255, size=(600, 800), dtype=np.uint8)) is None
    assert find_page(np.full((600, 800), 30, np.uint8)) is None


def _jpeg(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG")
    return buffer.getvalue()


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(Engines({}), translator=lambda p: list(p)))  # type: ignore[arg-type]


def test_flatten_endpoint_returns_a_jpeg(client: TestClient, make_page: PageMaker) -> None:
    photo = _photo(make_page([["Hello there"]]))
    response = client.post("/api/flatten", files={"file": ("a.jpg", _jpeg(photo), "image/jpeg")})
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    with Image.open(io.BytesIO(response.content)) as flat:
        assert flat.width < 1300 and flat.height < 1300


def test_flatten_endpoint_without_a_page(client: TestClient, make_page: PageMaker) -> None:
    page = _jpeg(make_page([["Only text"]]))
    response = client.post("/api/flatten", files={"file": ("a.jpg", page, "image/jpeg")})
    assert response.status_code == 204
    assert response.content == b""


def test_flatten_endpoint_rejects_large_uploads(client: TestClient) -> None:
    big = b"x" * (10 * 1024 * 1024 + 1)
    response = client.post("/api/flatten", files={"file": ("a.jpg", big, "image/jpeg")})
    assert response.status_code == 413


def test_flatten_endpoint_rejects_non_images(client: TestClient) -> None:
    response = client.post("/api/flatten", files={"file": ("a.txt", b"hello", "text/plain")})
    assert response.status_code == 400
