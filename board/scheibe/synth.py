"""Synthetic WDF-like dartboard and warped camera views for tests.

Geometry is regulation millimetres. Colours are flat: dark beds, light
beds, red/green rings, white wires. A dart is a dark line ending at a
known board point, with a thicker flight at the far end.
"""

from __future__ import annotations

import math
from typing import Any

import cv2
import numpy as np

from .calibration import (
    DOUBLE_INNER_MM,
    DOUBLE_OUTER_MM,
    INNER_BULL_MM,
    OUTER_BULL_MM,
    SEGMENT_ORDER,
    TRIPLE_INNER_MM,
    TRIPLE_OUTER_MM,
    Calibration,
    calibrate_from_points,
)

# BGR
COLOR_SURROUND = (28, 28, 28)
COLOR_DARK = (48, 48, 48)
COLOR_LIGHT = (210, 205, 190)
COLOR_RED = (40, 40, 190)
COLOR_GREEN = (40, 140, 40)
COLOR_WIRE = (235, 235, 235)
COLOR_BULL_OUTER = (40, 140, 40)
COLOR_BULL_INNER = (40, 40, 190)
COLOR_DART = (8, 8, 8)
COLOR_BG = (18, 18, 18)

TOPDOWN_SIZE = 900
TOPDOWN_RADIUS_MM = 270.0
VIEW_SIZE = (1280, 720)


def _mm_scale(size: int = TOPDOWN_SIZE, radius_mm: float = TOPDOWN_RADIUS_MM) -> float:
    return (size * 0.5 - 8.0) / radius_mm


def board_mm_to_topdown(
    x_mm: float,
    y_mm: float,
    size: int = TOPDOWN_SIZE,
    radius_mm: float = TOPDOWN_RADIUS_MM,
) -> tuple[float, float]:
    scale = _mm_scale(size, radius_mm)
    cx = cy = (size - 1) * 0.5
    # Image y grows downward; board +y is toward 20 (up on the picture).
    return cx + x_mm * scale, cy - y_mm * scale


def topdown_to_board_mm(
    x: float,
    y: float,
    size: int = TOPDOWN_SIZE,
    radius_mm: float = TOPDOWN_RADIUS_MM,
) -> tuple[float, float]:
    scale = _mm_scale(size, radius_mm)
    cx = cy = (size - 1) * 0.5
    return (x - cx) / scale, (cy - y) / scale


def render_topdown_board(
    size: int = TOPDOWN_SIZE,
    radius_mm: float = TOPDOWN_RADIUS_MM,
) -> np.ndarray:
    img = np.full((size, size, 3), COLOR_SURROUND, dtype=np.uint8)
    scale = _mm_scale(size, radius_mm)
    cx = cy = (size - 1) * 0.5

    def px(x_mm: float, y_mm: float) -> tuple[int, int]:
        x, y = board_mm_to_topdown(x_mm, y_mm, size, radius_mm)
        return int(round(x)), int(round(y))

    def radius_px(r_mm: float) -> int:
        return max(1, int(round(r_mm * scale)))

    # Beds: 20 segments, dark/light alternating, 20 is light? Real boards:
    # 20 is a dark bed. Alternate around the wheel.
    for i, _seg in enumerate(SEGMENT_ORDER):
        # Segment i is centred at 90° - i*18° in math angles (0 at +x, CCW),
        # with +y toward 20: centre math angle = 90 - i*18.
        centre_deg = 90.0 - i * 18.0
        a0 = math.radians(centre_deg - 9.0)
        a1 = math.radians(centre_deg + 9.0)
        dark = i % 2 == 0
        bed = COLOR_DARK if dark else COLOR_LIGHT
        ring = COLOR_RED if dark else COLOR_GREEN
        _fill_wedge(img, cx, cy, scale, OUTER_BULL_MM, TRIPLE_INNER_MM, a0, a1, bed)
        _fill_wedge(img, cx, cy, scale, TRIPLE_INNER_MM, TRIPLE_OUTER_MM, a0, a1, ring)
        _fill_wedge(img, cx, cy, scale, TRIPLE_OUTER_MM, DOUBLE_INNER_MM, a0, a1, bed)
        _fill_wedge(img, cx, cy, scale, DOUBLE_INNER_MM, DOUBLE_OUTER_MM, a0, a1, ring)

    cv2.circle(img, (int(round(cx)), int(round(cy))), radius_px(OUTER_BULL_MM), COLOR_BULL_OUTER, -1, cv2.LINE_AA)
    cv2.circle(img, (int(round(cx)), int(round(cy))), radius_px(INNER_BULL_MM), COLOR_BULL_INNER, -1, cv2.LINE_AA)

    # Wires
    for r in (INNER_BULL_MM, OUTER_BULL_MM, TRIPLE_INNER_MM, TRIPLE_OUTER_MM, DOUBLE_INNER_MM, DOUBLE_OUTER_MM):
        cv2.circle(img, (int(round(cx)), int(round(cy))), radius_px(r), COLOR_WIRE, 1, cv2.LINE_AA)
    for i in range(20):
        ang = math.radians(90.0 - 9.0 - i * 18.0)
        x0 = OUTER_BULL_MM * math.cos(ang)
        y0 = OUTER_BULL_MM * math.sin(ang)
        x1 = DOUBLE_OUTER_MM * math.cos(ang)
        y1 = DOUBLE_OUTER_MM * math.sin(ang)
        cv2.line(img, px(x0, y0), px(x1, y1), COLOR_WIRE, 1, cv2.LINE_AA)

    return img


def _fill_wedge(
    img: np.ndarray,
    cx: float,
    cy: float,
    scale: float,
    r0: float,
    r1: float,
    a0: float,
    a1: float,
    color: tuple[int, int, int],
) -> None:
    n = 10
    outer = []
    inner = []
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        outer.append([cx + r1 * scale * math.cos(a), cy - r1 * scale * math.sin(a)])
        inner.append([cx + r0 * scale * math.cos(a), cy - r0 * scale * math.sin(a)])
    pts = np.array(outer + inner[::-1], dtype=np.int32)
    cv2.fillPoly(img, [pts], color, lineType=cv2.LINE_AA)


def draw_dart_on_board(
    image: np.ndarray,
    tip_mm: tuple[float, float],
    *,
    length_mm: float = 70.0,
    shaft_px: int = 4,
    flight_px: int = 11,
    mapper=board_mm_to_topdown,
) -> np.ndarray:
    """Draw a dart on a top-down board. Tip is the thin end on the board."""
    out = image.copy()
    tx, ty = tip_mm
    r = math.hypot(tx, ty)
    if r < 1.0:
        dx, dy = 0.0, 1.0
    else:
        dx, dy = tx / r, ty / r
    # Flight sits further out from the bull than the tip.
    fx, fy = tx + dx * length_mm, ty + dy * length_mm
    p_tip = mapper(tx, ty)
    p_flight = mapper(fx, fy)
    p_tip_i = (int(round(p_tip[0])), int(round(p_tip[1])))
    p_flight_i = (int(round(p_flight[0])), int(round(p_flight[1])))
    # Shaft: most of the length, thin. Flight: last 22 mm, thick.
    mid_mm = (tx + dx * (length_mm - 22.0), ty + dy * (length_mm - 22.0))
    p_mid = mapper(*mid_mm)
    p_mid_i = (int(round(p_mid[0])), int(round(p_mid[1])))
    cv2.line(out, p_tip_i, p_mid_i, COLOR_DART, shaft_px, cv2.LINE_AA)
    cv2.line(out, p_mid_i, p_flight_i, COLOR_DART, flight_px, cv2.LINE_AA)
    cv2.circle(out, p_tip_i, max(1, shaft_px // 2), COLOR_DART, -1, cv2.LINE_AA)
    return out


def _topdown_homography_image_to_board(
    size: int = TOPDOWN_SIZE,
    radius_mm: float = TOPDOWN_RADIUS_MM,
) -> np.ndarray:
    src = []
    dst = []
    for x_mm, y_mm in ((0, 0), (0, 170), (170, 0), (-170, 0), (0, -170), (100, 100)):
        src.append(board_mm_to_topdown(x_mm, y_mm, size, radius_mm))
        dst.append((x_mm, y_mm))
    H, _ = cv2.findHomography(np.float32(src), np.float32(dst), method=0)
    return H


def topdown_calibration(size: int = TOPDOWN_SIZE) -> Calibration:
    H = _topdown_homography_image_to_board(size)
    bull = board_mm_to_topdown(0.0, 0.0, size)
    twenty = board_mm_to_topdown(0.0, DOUBLE_OUTER_MM, size)
    img_pts = []
    board_pts = []
    for x_mm, y_mm in _calib_board_points():
        img_pts.append(board_mm_to_topdown(x_mm, y_mm, size))
        board_pts.append((x_mm, y_mm))
    return calibrate_from_points(
        img_pts,
        board_pts,
        image_size=(size, size),
        k1=0.0,
        bull_pixel=bull,
        twenty_pixel=twenty,
    )


def _calib_board_points() -> list[tuple[float, float]]:
    pts = [(0.0, 0.0), (0.0, DOUBLE_OUTER_MM)]
    for r in (OUTER_BULL_MM, TRIPLE_INNER_MM, TRIPLE_OUTER_MM, DOUBLE_INNER_MM, DOUBLE_OUTER_MM):
        for i in range(8):
            ang = 2.0 * math.pi * i / 8.0
            pts.append((r * math.cos(ang), r * math.sin(ang)))
    return pts


def _view_homography_board_to_image(kind: str) -> np.ndarray:
    """Known board-mm → camera-pixel homographies for three oblique views."""
    w, h = VIEW_SIZE
    # Destination quads: board corners (±170, ±170) land in a trapezoid.
    src = np.float32(
        [
            [-170.0, 170.0],
            [170.0, 170.0],
            [170.0, -170.0],
            [-170.0, -170.0],
        ]
    )
    if kind == "left":
        dst = np.float32([[280, 90], [980, 150], [1040, 640], [220, 600]])
    elif kind == "right":
        dst = np.float32([[300, 150], [1000, 90], [1060, 600], [240, 640]])
    elif kind == "low":
        dst = np.float32([[340, 80], [940, 80], [1100, 660], [180, 660]])
    else:
        raise ValueError(kind)
    H = cv2.getPerspectiveTransform(src, dst)
    return H


def warp_board_to_view(topdown: np.ndarray, kind: str) -> tuple[np.ndarray, np.ndarray]:
    """Warp a top-down board into one camera view.

    Returns ``(image, H_image_to_board_mm)``.
    """
    H_board_to_img = _view_homography_board_to_image(kind)
    # top-down pixel → board mm → camera pixel
    H_td_to_board = _topdown_homography_image_to_board(topdown.shape[0])
    H_board_to_td = np.linalg.inv(H_td_to_board)
    H_td_to_img = H_board_to_img @ H_td_to_board
    view = cv2.warpPerspective(
        topdown,
        H_td_to_img,
        VIEW_SIZE,
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=COLOR_BG,
    )
    H_img_to_board = np.linalg.inv(H_board_to_img)
    return view, H_img_to_board


def _map_board_to_view(H_img_to_board: np.ndarray, x_mm: float, y_mm: float) -> tuple[float, float]:
    H_board_to_img = np.linalg.inv(H_img_to_board)
    pt = cv2.perspectiveTransform(np.array([[[x_mm, y_mm]]], dtype=np.float64), H_board_to_img)
    return float(pt[0, 0, 0]), float(pt[0, 0, 1])


def view_calibration(kind: str) -> Calibration:
    H_board_to_img = _view_homography_board_to_image(kind)
    H_img_to_board = np.linalg.inv(H_board_to_img)
    img_pts = []
    board_pts = []
    for x_mm, y_mm in _calib_board_points():
        img_pts.append(_map_board_to_view(H_img_to_board, x_mm, y_mm))
        board_pts.append((x_mm, y_mm))
    bull = _map_board_to_view(H_img_to_board, 0.0, 0.0)
    twenty = _map_board_to_view(H_img_to_board, 0.0, DOUBLE_OUTER_MM)
    return calibrate_from_points(
        img_pts,
        board_pts,
        image_size=VIEW_SIZE,
        k1=0.0,
        bull_pixel=bull,
        twenty_pixel=twenty,
    )


def render_view_with_optional_dart(
    kind: str,
    tip_mm: tuple[float, float] | None = None,
) -> tuple[np.ndarray, Calibration]:
    board = render_topdown_board()
    if tip_mm is not None:
        board = draw_dart_on_board(board, tip_mm)
    view, _H = warp_board_to_view(board, kind)
    return view, view_calibration(kind)


def three_oblique_views(
    tip_mm: tuple[float, float] | None = None,
) -> list[dict[str, Any]]:
    views = []
    for kind in ("left", "right", "low"):
        image, calib = render_view_with_optional_dart(kind, tip_mm)
        views.append({"kind": kind, "image": image, "calib": calib})
    return views


def topdown_scene(tip_mm: tuple[float, float] | None = None) -> dict[str, Any]:
    board = render_topdown_board()
    image = board if tip_mm is None else draw_dart_on_board(board, tip_mm)
    return {
        "kind": "topdown",
        "image": image,
        "reference": board,
        "calib": topdown_calibration(),
        "tip_mm": tip_mm,
    }


def point_line_distance_mm(
    point: tuple[float, float],
    a: tuple[float, float],
    b: tuple[float, float],
) -> float:
    p = np.array(point, dtype=np.float64)
    a = np.array(a, dtype=np.float64)
    b = np.array(b, dtype=np.float64)
    ab = b - a
    denom = float(np.dot(ab, ab))
    if denom < 1e-12:
        return float(np.hypot(*(p - a)))
    t = float(np.dot(p - a, ab) / denom)
    proj = a + t * ab
    return float(np.hypot(*(p - proj)))
