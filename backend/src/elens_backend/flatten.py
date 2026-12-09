"""拉正書頁：找出照片裡的書頁（亮、大、近似四邊形）四個角，做透視校正。

做法：縮小加速 → 模糊 → Otsu 二值化（書頁比背景亮）→ 閉運算補掉頁面上的字 →
找最大的外輪廓 → 多邊形近似成四個角 → 在原圖上做透視轉換。
找不到（沒有夠大的四邊形，或書頁已經佔滿整張）就回傳 None，呼叫端改用原圖。
只處理平面的透視變形，不處理書頁彎曲。
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
import numpy.typing as npt
from PIL import Image

_WORK_SIZE = 1000  # 找角時把長邊縮到這麼大，夠準也夠快
_MIN_AREA_RATIO = 0.2  # 書頁至少佔畫面這個比例
_FULL_FRAME_RATIO = 0.92  # 超過這個比例：照片已經只拍到書頁，不需要拉正
_MAX_OUTPUT_SIDE = 4000
_MIN_WORK_SIDE = 50
_CORNER_MARGIN = 0.02  # 角落離照片四角這麼近（邊長的比例）就算貼在照片角上
_MAX_FRAME_CORNERS = 2  # 超過這麼多個角貼在照片角上，就不是書頁
_EPSILONS = (0.02, 0.03, 0.04, 0.05, 0.06)  # 多邊形近似的容許誤差（周長的比例）


@dataclass(frozen=True)
class Page:
    """書頁四個角（原圖像素座標），順序：左上、右上、右下、左下。"""

    corners: tuple[tuple[float, float], ...]


def _order(points: npt.NDArray[np.float64]) -> npt.NDArray[np.float64]:
    """排成左上、右上、右下、左下。

    先依對中心的角度排成順時針，再挑「上緣最接近水平」的那個角當左上。
    看不出文字方向，所以傾斜超過 45° 的書頁會被轉成側躺（已知限制）。
    """
    center = points.mean(axis=0)
    angles = np.arctan2(points[:, 1] - center[1], points[:, 0] - center[0])
    clockwise = points[np.argsort(angles)]  # 影像座標 y 向下：角度遞增就是順時針

    def tilt(start: int) -> float:
        dx, dy = clockwise[(start + 1) % 4] - clockwise[start]
        return abs(float(np.arctan2(dy, dx)))  # 上緣往右走：越接近 0 越水平

    start = min(range(4), key=tilt)
    return np.roll(clockwise, -start, axis=0)


def _mostly_frame(quad: npt.NDArray[np.float64], width: int, height: int) -> bool:
    """四邊形有三個以上的角貼在照片角上：其實是整張照片缺一角（桌面、背景也很亮），不是書頁。

    硬拉會把畫面扭歪、放大，文字反而切不出來。
    只有兩個角貼在照片角上，通常是書頁超出畫面一邊，用看得到的那條邊拉正仍然合理，照樣拉。
    """
    margin = _CORNER_MARGIN * max(width, height)
    frame = np.array([[0, 0], [width, 0], [width, height], [0, height]], np.float64)
    distances = np.linalg.norm(quad[:, None, :] - frame[None, :, :], axis=2)
    return int((distances.min(axis=1) < margin).sum()) > _MAX_FRAME_CORNERS


def find_page(gray: npt.NDArray[np.uint8]) -> Page | None:
    height, width = gray.shape
    scale = _WORK_SIZE / max(height, width)
    if min(height, width) * scale < _MIN_WORK_SIDE:
        return None  # 極端細長的圖（例如 5 x 30000）：縮小後沒有東西可找
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    blurred = cv2.GaussianBlur(small, (5, 5), 0)
    _, bright = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    # 閉運算：把書頁上的黑字補成白色，書頁變成一整塊
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (25, 25))
    bright = cv2.morphologyEx(bright, cv2.MORPH_CLOSE, kernel)
    contours, _ = cv2.findContours(bright, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    contour = max(contours, key=cv2.contourArea)
    frame_area = small.shape[0] * small.shape[1]
    area = cv2.contourArea(contour)
    if area < _MIN_AREA_RATIO * frame_area:
        return None
    hull = cv2.convexHull(contour)
    perimeter = cv2.arcLength(hull, True)
    quad = None
    for epsilon in _EPSILONS:
        approx = cv2.approxPolyDP(hull, epsilon * perimeter, True)
        if len(approx) == 4:
            quad = approx.reshape(4, 2).astype(np.float64)
            break
    if quad is None:
        return None
    if cv2.contourArea(quad.astype(np.float32)) > _FULL_FRAME_RATIO * frame_area:
        return None
    if _mostly_frame(quad, small.shape[1], small.shape[0]):
        return None
    corners = _order(quad / scale)
    return Page(tuple((float(x), float(y)) for x, y in corners))


def flatten(image: Image.Image, page: Page) -> Image.Image:
    """把書頁拉成正面看的長方形；輸出大小依四邊長度決定，長邊最多 4000 像素。"""
    src = np.array(page.corners, dtype=np.float32)
    top_left, top_right, bottom_right, bottom_left = src
    width = max(np.linalg.norm(top_right - top_left), np.linalg.norm(bottom_right - bottom_left))
    height = max(np.linalg.norm(bottom_left - top_left), np.linalg.norm(bottom_right - top_right))
    shrink = min(1.0, _MAX_OUTPUT_SIDE / max(width, height))
    out_w, out_h = max(1, round(width * shrink)), max(1, round(height * shrink))
    dst = np.array([[0, 0], [out_w - 1, 0], [out_w - 1, out_h - 1], [0, out_h - 1]], np.float32)
    matrix = cv2.getPerspectiveTransform(src, dst)
    # 已經是 RGB 就不再複製一份（4000 萬像素的照片一份約 120 MB）
    pixels = np.asarray(image if image.mode == "RGB" else image.convert("RGB"))
    warped = cv2.warpPerspective(pixels, matrix, (out_w, out_h), flags=cv2.INTER_LINEAR)
    return Image.fromarray(warped, mode="RGB")
