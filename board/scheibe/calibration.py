"""Dartboard calibration: image pixels to board millimetres.

Board frame: origin at the bull, +x to the right, +y toward the 20.

Homography maps *undistorted* pixels to board millimetres. A one-parameter
radial model ``r' = r * (1 + k1 * r^2)`` (r normalised by half the image
diagonal) is applied first. When k1 cannot be estimated the stored value
is 0; later refinement can fill it in.

Play is allowed only when reprojection RMS is at most 2.0 mm and the
mapped 20 pixel lands in the top (20) segment.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Sequence

import cv2
import numpy as np

# WDF 2018 rule 4.01 bed edges, same numbers as scheibe.geometry.
INNER_BULL_MM = 6.35
OUTER_BULL_MM = 15.9
TRIPLE_INNER_MM = 99.4
TRIPLE_OUTER_MM = 107.4
DOUBLE_INNER_MM = 162.0
DOUBLE_OUTER_MM = 170.0
BOARD_MASK_RADIUS_MM = 185.0

# Clockwise from the 20, matching a board facing the player.
SEGMENT_ORDER = (20, 1, 18, 4, 13, 6, 10, 15, 2, 17, 3, 19, 7, 16, 8, 11, 14, 9, 12, 5)

PLAY_RMS_LIMIT_MM = 2.0
TWENTY_SEGMENT_HALF_DEG = 9.0

RING_RADII_MM = (
    INNER_BULL_MM,
    OUTER_BULL_MM,
    TRIPLE_INNER_MM,
    TRIPLE_OUTER_MM,
    DOUBLE_INNER_MM,
    DOUBLE_OUTER_MM,
)


@dataclass
class Calibration:
    image_size: tuple[int, int]
    homography: np.ndarray
    k1: float = 0.0
    bull_pixel: tuple[float, float] | None = None
    twenty_pixel: tuple[float, float] | None = None
    quality: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.homography = np.asarray(self.homography, dtype=np.float64).reshape(3, 3)
        self.image_size = (int(self.image_size[0]), int(self.image_size[1]))
        self.k1 = float(self.k1)
        if self.bull_pixel is not None:
            self.bull_pixel = (float(self.bull_pixel[0]), float(self.bull_pixel[1]))
        if self.twenty_pixel is not None:
            self.twenty_pixel = (float(self.twenty_pixel[0]), float(self.twenty_pixel[1]))


def _as_xy(points: Sequence[Sequence[float]] | np.ndarray) -> np.ndarray:
    arr = np.asarray(points, dtype=np.float64)
    if arr.ndim != 2 or arr.shape[1] != 2:
        raise ValueError("points must be an Nx2 array of (x, y)")
    return arr


def _optical_center(image_size: tuple[int, int]) -> tuple[float, float]:
    w, h = image_size
    return (w - 1) * 0.5, (h - 1) * 0.5


def _norm_scale(image_size: tuple[int, int]) -> float:
    w, h = image_size
    return 0.5 * math.hypot(w, h)


def undistort_points(
    points: np.ndarray,
    k1: float,
    image_size: tuple[int, int],
) -> np.ndarray:
    """Map distorted pixels to the pinhole plane. Identity when k1 is 0."""
    pts = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    if abs(k1) < 1e-15:
        return pts.copy()
    cx, cy = _optical_center(image_size)
    scale = _norm_scale(image_size)
    dx = (pts[:, 0] - cx) / scale
    dy = (pts[:, 1] - cy) / scale
    r2 = dx * dx + dy * dy
    factor = 1.0 + k1 * r2
    out = np.empty_like(pts)
    out[:, 0] = cx + dx * factor * scale
    out[:, 1] = cy + dy * factor * scale
    return out


def distort_points(
    points: np.ndarray,
    k1: float,
    image_size: tuple[int, int],
    iterations: int = 8,
) -> np.ndarray:
    """Inverse of :func:`undistort_points` by fixed-point iteration."""
    pts = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    if abs(k1) < 1e-15:
        return pts.copy()
    guess = pts.copy()
    for _ in range(iterations):
        mapped = undistort_points(guess, k1, image_size)
        guess = guess + (pts - mapped)
    return guess


def _homography_map(H: np.ndarray, points: np.ndarray) -> np.ndarray:
    pts = np.asarray(points, dtype=np.float64).reshape(-1, 1, 2)
    mapped = cv2.perspectiveTransform(pts, H)
    return mapped.reshape(-1, 2)


def _invert_homography(H: np.ndarray) -> np.ndarray:
    inv = np.linalg.inv(H)
    return inv / inv[2, 2]


def calibrate_from_points(
    image_points: Sequence[Sequence[float]] | np.ndarray,
    board_points: Sequence[Sequence[float]] | np.ndarray,
    *,
    image_size: tuple[int, int] | None = None,
    k1: float = 0.0,
    bull_pixel: tuple[float, float] | None = None,
    twenty_pixel: tuple[float, float] | None = None,
) -> Calibration:
    """Fit a homography from undistorted image pixels to board millimetres."""
    img = _as_xy(image_points)
    board = _as_xy(board_points)
    if len(img) != len(board):
        raise ValueError("image_points and board_points must have the same length")
    if len(img) < 4:
        raise ValueError("homography needs at least four point pairs")

    if image_size is None:
        max_x = float(np.max(img[:, 0]))
        max_y = float(np.max(img[:, 1]))
        image_size = (int(math.ceil(max_x + 1)), int(math.ceil(max_y + 1)))

    undist = undistort_points(img, k1, image_size)
    H, mask = cv2.findHomography(undist, board, method=0)
    if H is None:
        raise ValueError("homography fit failed")

    if bull_pixel is None:
        # Point closest to board origin, if any correspondence is near the bull.
        dist = np.hypot(board[:, 0], board[:, 1])
        bull_pixel = (float(img[int(np.argmin(dist)), 0]), float(img[int(np.argmin(dist)), 1]))
    if twenty_pixel is None:
        # Prefer a correspondence near (0, DOUBLE_OUTER) if present.
        target = np.array([0.0, DOUBLE_OUTER_MM])
        dist20 = np.hypot(board[:, 0] - target[0], board[:, 1] - target[1])
        twenty_pixel = (
            float(img[int(np.argmin(dist20)), 0]),
            float(img[int(np.argmin(dist20)), 1]),
        )

    calib = Calibration(
        image_size=image_size,
        homography=H,
        k1=float(k1),
        bull_pixel=bull_pixel,
        twenty_pixel=twenty_pixel,
    )
    calib.quality = evaluate_quality(calib, img, board)
    return calib


def image_to_board(calib: Calibration, x: float, y: float) -> tuple[float, float]:
    undist = undistort_points(np.array([[x, y]], dtype=np.float64), calib.k1, calib.image_size)
    mapped = _homography_map(calib.homography, undist)[0]
    return float(mapped[0]), float(mapped[1])


def board_to_image(calib: Calibration, x_mm: float, y_mm: float) -> tuple[float, float]:
    H_inv = _invert_homography(calib.homography)
    undist = _homography_map(H_inv, np.array([[x_mm, y_mm]], dtype=np.float64))
    distorted = distort_points(undist, calib.k1, calib.image_size)[0]
    return float(distorted[0]), float(distorted[1])


def line_to_board(
    calib: Calibration,
    p1: Sequence[float],
    p2: Sequence[float],
) -> tuple[tuple[float, float], tuple[float, float]]:
    """Map two image pixels of a dart axis onto the board plane."""
    a = image_to_board(calib, float(p1[0]), float(p1[1]))
    b = image_to_board(calib, float(p2[0]), float(p2[1]))
    return a, b


def segment_number(x_mm: float, y_mm: float) -> int | None:
    """Return the numbered segment, 25 for bulls, or None outside the double."""
    r = math.hypot(x_mm, y_mm)
    if r <= INNER_BULL_MM:
        return 25
    if r <= OUTER_BULL_MM:
        return 25
    if r > DOUBLE_OUTER_MM + 1.0:
        return None
    # 0° at +y (the 20), clockwise positive.
    angle = math.degrees(math.atan2(x_mm, y_mm))
    idx = int(math.floor((angle + TWENTY_SEGMENT_HALF_DEG) % 360.0 / 18.0))
    return SEGMENT_ORDER[idx]


def twenty_lands_in_top_segment(calib: Calibration) -> bool:
    if calib.twenty_pixel is None:
        return False
    x_mm, y_mm = image_to_board(calib, calib.twenty_pixel[0], calib.twenty_pixel[1])
    if y_mm <= 0:
        return False
    # A click on the outer-double wire can land a couple of millimetres
    # outside the scoring radius after pixel rounding.
    if math.hypot(x_mm, y_mm) > DOUBLE_OUTER_MM + 4.0:
        return False
    angle = math.degrees(math.atan2(x_mm, y_mm))
    return abs(angle) <= TWENTY_SEGMENT_HALF_DEG + 1.0


def evaluate_quality(
    calib: Calibration,
    image_points: Sequence[Sequence[float]] | np.ndarray | None = None,
    board_points: Sequence[Sequence[float]] | np.ndarray | None = None,
) -> dict[str, Any]:
    rms = None
    if image_points is not None and board_points is not None:
        img = _as_xy(image_points)
        board = _as_xy(board_points)
        mapped = np.array(
            [image_to_board(calib, float(p[0]), float(p[1])) for p in img],
            dtype=np.float64,
        )
        err = np.hypot(mapped[:, 0] - board[:, 0], mapped[:, 1] - board[:, 1])
        rms = float(np.sqrt(np.mean(err * err))) if len(err) else None

    twenty_ok = twenty_lands_in_top_segment(calib)
    acceptable = rms is not None and rms <= PLAY_RMS_LIMIT_MM and twenty_ok
    return {
        "rms_mm": rms,
        "twenty_in_top_segment": twenty_ok,
        "acceptable_for_play": acceptable,
        "k1": calib.k1,
        "play_rms_limit_mm": PLAY_RMS_LIMIT_MM,
    }


def is_acceptable_for_play(calib: Calibration) -> bool:
    quality = calib.quality or evaluate_quality(calib)
    rms = quality.get("rms_mm")
    if rms is None:
        return False
    return bool(rms <= PLAY_RMS_LIMIT_MM and quality.get("twenty_in_top_segment"))


def standard_ring_correspondences(
    bull_pixel: tuple[float, float],
    twenty_pixel: tuple[float, float],
    image_size: tuple[int, int],
) -> tuple[np.ndarray, np.ndarray]:
    """Build a coarse point set from bull + a pixel on the 20.

    The twenty pixel is treated as lying on the outer double at the 20
    unless it is clearly closer to the bull, in which case it is taken as
    a point on the 20 axis whose board radius is inferred from the
    bull–twenty pixel distance versus the outer-double radius.
    """
    bx, by = bull_pixel
    tx, ty = twenty_pixel
    vx, vy = tx - bx, ty - by
    length = math.hypot(vx, vy)
    if length < 1.0:
        raise ValueError("bull and twenty pixels are too close")

    # Assume the supplied 20 pixel sits on the outer double wire.
    px_per_mm = length / DOUBLE_OUTER_MM
    ux, uy = vx / length, vy / length
    # Image +y is down; board +y is toward 20. Build a local frame:
    # board +y maps to the bull→twenty vector; board +x is that vector rotated
    # 90° clockwise in image space (x right, y down) so +x stays to the right
    # of the player when 20 is up.
    # Rotate (ux, uy) by -90° (clockwise in y-down? ): board +x (right) →
    # image direction (uy, -ux) if +y_board is (ux, uy)...
    # If 20 is up, (ux, uy) ≈ (0, -1). Board +x should be image +x (1, 0).
    # Rotate (ux, uy) 90° CCW: (-uy, ux) → (1, 0). Yes.
    rx, ry = -uy, ux

    board_pts: list[list[float]] = [[0.0, 0.0], [0.0, DOUBLE_OUTER_MM]]
    image_pts: list[list[float]] = [[bx, by], [tx, ty]]

    def add_ring(radius: float, n: int) -> None:
        for i in range(n):
            ang = 2.0 * math.pi * i / n
            # board: +y toward 20, +x right; angle 0 at +x, CCW
            bx_mm = radius * math.cos(ang)
            by_mm = radius * math.sin(ang)
            # image offset: board +x → (rx, ry), board +y → (ux, uy)
            ix = bx + (bx_mm * rx + by_mm * ux) * px_per_mm
            iy = by + (bx_mm * ry + by_mm * uy) * px_per_mm
            if 0 <= ix < image_size[0] and 0 <= iy < image_size[1]:
                board_pts.append([bx_mm, by_mm])
                image_pts.append([ix, iy])

    add_ring(OUTER_BULL_MM, 8)
    add_ring(TRIPLE_OUTER_MM, 12)
    add_ring(DOUBLE_OUTER_MM, 16)
    return np.asarray(image_pts, dtype=np.float64), np.asarray(board_pts, dtype=np.float64)


def _rotate_vec(vec: np.ndarray, deg: float) -> np.ndarray:
    ang = math.radians(deg)
    c, s = math.cos(ang), math.sin(ang)
    return np.array([c * vec[0] - s * vec[1], s * vec[0] + c * vec[1]], dtype=np.float64)


def _sample_ray(
    gray: np.ndarray,
    origin: np.ndarray,
    direction: np.ndarray,
    r_max: float,
    step: float = 0.5,
) -> tuple[np.ndarray, np.ndarray]:
    h, w = gray.shape[:2]
    rs: list[float] = []
    vals: list[float] = []
    r = 1.0
    while r <= r_max:
        x = origin[0] + direction[0] * r
        y = origin[1] + direction[1] * r
        if 1.0 <= x < w - 1 and 1.0 <= y < h - 1:
            vals.append(float(gray[int(round(y)), int(round(x))]))
            rs.append(r)
        r += step
    return np.asarray(rs, dtype=np.float64), np.asarray(vals, dtype=np.float64)


def _group_wire_radii(
    rs: np.ndarray,
    vals: np.ndarray,
    *,
    min_grad: float = 9.0,
    join_px: float = 5.5,
) -> list[float]:
    if len(vals) < 8:
        return []
    grad = np.abs(np.diff(vals.astype(np.float32)))
    raw: list[float] = []
    for i in range(1, len(grad) - 1):
        if grad[i] >= min_grad and grad[i] >= grad[i - 1] and grad[i] >= grad[i + 1]:
            raw.append(float(rs[i]))
    groups: list[list[float]] = []
    for radius in raw:
        if not groups or radius - groups[-1][-1] > join_px:
            groups.append([radius])
        else:
            groups[-1].append(radius)
    return [float(np.mean(g)) for g in groups]


def _ridge_score(
    gray: np.ndarray,
    bull: np.ndarray,
    ang_deg: float,
    r0: float,
    r1: float,
) -> float:
    """How strongly a diameter looks like a thin bright radial wire."""
    ang = math.radians(ang_deg)
    direction = np.array([math.cos(ang), math.sin(ang)], dtype=np.float64)
    normal = np.array([-direction[1], direction[0]], dtype=np.float64)
    h, w = gray.shape[:2]
    acc: list[float] = []
    for sign in (1.0, -1.0):
        r = r0
        while r <= r1:
            centre = bull + sign * direction * r
            samples = []
            ok = True
            for offset in (-3.0, 0.0, 3.0):
                q = centre + normal * offset
                if not (1.0 <= q[0] < w - 1 and 1.0 <= q[1] < h - 1):
                    ok = False
                    break
                samples.append(float(gray[int(round(q[1])), int(round(q[0]))]))
            if ok:
                acc.append(samples[1] - 0.5 * (samples[0] + samples[2]))
            r += 1.0
    if not acc:
        return -999.0
    return float(np.mean(acc))


def _find_radial_diameters(
    gray: np.ndarray,
    bull: np.ndarray,
    axis_len: float,
) -> list[float]:
    """Return up to 10 wire diameters as angles in [0, 180)."""
    r0 = 0.25 * axis_len
    r1 = 0.95 * axis_len
    scores = np.array(
        [_ridge_score(gray, bull, i * 0.5, r0, r1) for i in range(360)],
        dtype=np.float64,
    )
    peaks: list[tuple[float, float]] = []
    for i in range(len(scores)):
        if (
            scores[i] >= scores[i - 1]
            and scores[i] >= scores[(i + 1) % len(scores)]
            and scores[i] > 6.0
        ):
            peaks.append((float(scores[i]), i * 0.5))
    peaks.sort(reverse=True)
    chosen: list[float] = []
    for _score, ang in peaks:
        if all(min(abs(ang - other), 180.0 - abs(ang - other)) >= 3.5 for other in chosen):
            chosen.append(ang)
        if len(chosen) >= 10:
            break
    return sorted(chosen)


def _angle_of(vec: np.ndarray) -> float:
    return math.degrees(math.atan2(float(vec[1]), float(vec[0]))) % 360.0


def _dir_from_angle(ang_deg: float) -> np.ndarray:
    ang = math.radians(ang_deg)
    return np.array([math.cos(ang), math.sin(ang)], dtype=np.float64)


def _match_rings_on_ray(
    gray: np.ndarray,
    bull: np.ndarray,
    direction: np.ndarray,
    r_max: float,
) -> list[tuple[float, float]]:
    """Return (radius_mm, radius_px) pairs found along one segment centre."""
    rs, vals = _sample_ray(gray, bull, direction, r_max)
    wires = _group_wire_radii(rs, vals, min_grad=6.0)
    if len(wires) < 3:
        return []

    def _tight(a: float, b: float) -> bool:
        return (b - a) <= max(5.0, 0.12 * b)

    usable = list(wires)
    # A lone edge just outside a tight pair is surround. A lone edge much
    # farther out is a foreshortened outer double whose partner was missed.
    while (
        len(usable) >= 3
        and not _tight(usable[-2], usable[-1])
        and _tight(usable[-3], usable[-2])
        and usable[-1] < usable[-2] * 1.12
    ):
        usable.pop()

    matched: list[tuple[float, float]] = []
    remaining = list(usable)

    if len(remaining) >= 2 and _tight(remaining[-2], remaining[-1]):
        matched.append((DOUBLE_INNER_MM, remaining[-2]))
        matched.append((DOUBLE_OUTER_MM, remaining[-1]))
        remaining = remaining[:-2]
    elif remaining:
        # Foreshortened outer double can collapse to one detected wire.
        matched.append((DOUBLE_OUTER_MM, remaining[-1]))
        remaining = remaining[:-1]
    else:
        return []

    outer_ref = matched[-1][1]

    if len(remaining) >= 2 and _tight(remaining[-2], remaining[-1]) and remaining[-1] < outer_ref * 0.92:
        matched.append((TRIPLE_INNER_MM, remaining[-2]))
        matched.append((TRIPLE_OUTER_MM, remaining[-1]))
        remaining = remaining[:-2]

    if len(remaining) >= 2 and _tight(remaining[-2], remaining[-1]) and remaining[-1] < outer_ref * 0.45:
        matched.append((INNER_BULL_MM, remaining[-2]))
        matched.append((OUTER_BULL_MM, remaining[-1]))

    return matched


def fit_rings_from_bull_and_twenty(
    image: np.ndarray,
    bull_pixel: tuple[float, float],
    twenty_pixel: tuple[float, float],
) -> tuple[np.ndarray, np.ndarray] | None:
    """Detect ring wires from a bull click and a pixel on the 20.

    Radial wires are found by ridge contrast. Segment centres are the
    bisectors of neighbouring wires. The 20 is the segment whose centre
    lies closest to the supplied twenty pixel.
    """
    gray = cv2.GaussianBlur(_to_gray(image), (3, 3), 0)
    bull = np.array(bull_pixel, dtype=np.float64)
    twenty = np.array(twenty_pixel, dtype=np.float64)
    axis = twenty - bull
    axis_len = float(np.linalg.norm(axis))
    if axis_len < 8.0:
        return None

    diameters = _find_radial_diameters(gray, bull, axis_len)
    if len(diameters) < 10:
        return None

    # Each diameter contributes two opposite boundary rays.
    boundaries = sorted((d % 360.0) for d in diameters) + sorted(((d + 180.0) % 360.0) for d in diameters)
    boundaries = sorted(set(round(b, 5) for b in boundaries))
    if len(boundaries) < 20:
        # Rounding collisions are unlikely; rebuild exactly.
        boundaries = sorted([(d % 360.0) for d in diameters] + [((d + 180.0) % 360.0) for d in diameters])

    twenty_ang = _angle_of(axis)

    def _bisector(a: float, b: float) -> float:
        # Mid-angle walking forward from a to b.
        delta = (b - a) % 360.0
        return (a + 0.5 * delta) % 360.0

    centres: list[tuple[float, float, float]] = []
    for i in range(len(boundaries)):
        a = boundaries[i]
        b = boundaries[(i + 1) % len(boundaries)]
        centres.append((_bisector(a, b), a, b))

    # Segment 20 is the gap whose bisector is nearest the twenty click.
    def _ang_dist(a: float, b: float) -> float:
        d = abs(a - b) % 360.0
        return min(d, 360.0 - d)

    idx20 = min(range(len(centres)), key=lambda i: _ang_dist(centres[i][0], twenty_ang))

    # Clockwise on the board follows increasing image atan2 (y down).
    # Verify by checking that the next centre after 20 is nearer the
    # clockwise side of the twenty ray; if not, reverse the centre order.
    ordered = [centres[(idx20 + k) % len(centres)] for k in range(len(centres))]
    next_ang = ordered[1][0]
    # Vector of twenty and of the next centre.
    cw_probe = _dir_from_angle(twenty_ang)
    # Clockwise perpendicular in y-down coordinates.
    cw_perp = np.array([-cw_probe[1], cw_probe[0]])
    next_dir = _dir_from_angle(next_ang)
    if float(np.dot(next_dir, cw_perp)) < 0:
        ordered = [centres[(idx20 - k) % len(centres)] for k in range(len(centres))]

    image_pts: list[list[float]] = [bull.tolist()]
    board_pts: list[list[float]] = [[0.0, 0.0]]
    # Keep the caller's twenty click as a correspondence on the 20 axis.
    # Radius is unknown until rings are read; filled after the 20 ray.
    twenty_board_y: float | None = None

    for i, (centre_ang, _a, _b) in enumerate(ordered):
        direction = _dir_from_angle(centre_ang)
        # Perspective can stretch the far side well past the bull–20 length.
        r_max = float(math.hypot(gray.shape[1], gray.shape[0]))
        matched = _match_rings_on_ray(gray, bull, direction, r_max)
        if i == 0:
            outer = [px for mm, px in matched if abs(mm - DOUBLE_OUTER_MM) < 1e-6]
            if outer:
                # Place the twenty click on the 20 axis at the radius implied
                # by its distance relative to the detected outer double.
                twenty_board_y = DOUBLE_OUTER_MM * (axis_len / outer[0])
                twenty_board_y = float(np.clip(twenty_board_y, 0.0, DOUBLE_OUTER_MM + 8.0))
        ang = math.radians(90.0 - i * 18.0)
        for radius_mm, radius_px in matched:
            pix = bull + direction * radius_px
            image_pts.append([float(pix[0]), float(pix[1])])
            board_pts.append([radius_mm * math.cos(ang), radius_mm * math.sin(ang)])

    if twenty_board_y is None:
        twenty_board_y = DOUBLE_OUTER_MM
    image_pts.append(twenty.tolist())
    board_pts.append([0.0, twenty_board_y])

    if len(image_pts) < 16:
        return None
    return np.asarray(image_pts, dtype=np.float64), np.asarray(board_pts, dtype=np.float64)


def calibrate_from_bull_and_twenty(
    bull_pixel: tuple[float, float],
    twenty_pixel: tuple[float, float],
    image_size: tuple[int, int],
    *,
    image: np.ndarray | None = None,
    k1: float = 0.0,
) -> Calibration:
    """Minimum manual calibration: bull + 20, then ring-wire homography.

    With an image, wires are sampled and a real homography is fitted.
    Without an image a similarity guess is stored but marked not playable
    until ring points or a frame are supplied — two clicks cannot measure
    perspective.
    """
    if image is not None:
        fitted = fit_rings_from_bull_and_twenty(image, bull_pixel, twenty_pixel)
        if fitted is not None:
            img_pts, board_pts = fitted
            return calibrate_from_points(
                img_pts,
                board_pts,
                image_size=image_size,
                k1=k1,
                bull_pixel=bull_pixel,
                twenty_pixel=twenty_pixel,
            )

    img_pts, board_pts = standard_ring_correspondences(bull_pixel, twenty_pixel, image_size)
    calib = calibrate_from_points(
        img_pts,
        board_pts,
        image_size=image_size,
        k1=k1,
        bull_pixel=bull_pixel,
        twenty_pixel=twenty_pixel,
    )
    if image is None:
        calib.quality["rms_mm"] = None
        calib.quality["acceptable_for_play"] = False
        calib.quality["note"] = (
            "Similarity guess from bull and 20 only; supply ring points or "
            "an image so wires can be fitted before play."
        )
        return calib
    return refine_rings(image, calib)


def _to_gray(image: np.ndarray) -> np.ndarray:
    if image.ndim == 2:
        return image
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)


def _sample_ring_edges(
    gray: np.ndarray,
    calib: Calibration,
    radius_mm: float,
    samples: int = 72,
) -> tuple[list[list[float]], list[list[float]]]:
    """Walk expected ring positions and snap to the nearest strong edge."""
    h, w = gray.shape[:2]
    image_pts: list[list[float]] = []
    board_pts: list[list[float]] = []
    search = 8.0  # mm along the radius

    for i in range(samples):
        ang = 2.0 * math.pi * i / samples
        cx_mm = radius_mm * math.cos(ang)
        cy_mm = radius_mm * math.sin(ang)
        # Sample a short radial profile in board millimetres.
        best = None
        best_score = 0.0
        prev_val = None
        steps = 17
        for s in range(steps):
            t = -search + (2.0 * search) * s / (steps - 1)
            r = radius_mm + t
            if r <= 1.0:
                continue
            x_mm = r * math.cos(ang)
            y_mm = r * math.sin(ang)
            ix, iy = board_to_image(calib, x_mm, y_mm)
            if not (1 <= ix < w - 1 and 1 <= iy < h - 1):
                prev_val = None
                continue
            val = float(gray[int(round(iy)), int(round(ix))])
            if prev_val is not None:
                score = abs(val - prev_val)
                if score > best_score:
                    best_score = score
                    # Edge sits between this sample and the previous one.
                    best = (x_mm, y_mm, ix, iy)
            prev_val = val
        if best is not None and best_score >= 12.0:
            # Re-project the snapped board guess only if the pixel is valid.
            image_pts.append([best[2], best[3]])
            # Keep the *expected* board angle but radius of the snap along
            # the same ray, using the millimetre of the stronger sample.
            snap_r = math.hypot(best[0], best[1])
            board_pts.append([snap_r * math.cos(ang), snap_r * math.sin(ang)])
            # The expected ring is a wire: snap the board radius back to the
            # known ring so the homography is pulled onto regulation geometry.
            board_pts[-1] = [cx_mm, cy_mm]
    return image_pts, board_pts


def _estimate_k1(
    image_points: np.ndarray,
    board_points: np.ndarray,
    image_size: tuple[int, int],
) -> float:
    """Pick a mild k1 that lowers reprojection RMS; else return 0."""
    best_k = 0.0
    try:
        base = calibrate_from_points(image_points, board_points, image_size=image_size, k1=0.0)
        best_rms = base.quality.get("rms_mm") or 1e9
    except ValueError:
        return 0.0

    for k1 in np.linspace(-0.25, 0.25, 21):
        if abs(k1) < 1e-12:
            continue
        try:
            trial = calibrate_from_points(
                image_points, board_points, image_size=image_size, k1=float(k1)
            )
        except ValueError:
            continue
        rms = trial.quality.get("rms_mm")
        if rms is not None and rms + 0.05 < best_rms:
            best_rms = rms
            best_k = float(k1)
    return best_k


def refine_rings(image: np.ndarray, calib: Calibration) -> Calibration:
    """Nudge the homography by sampling expected ring wires.

    On failure the input calibration is returned with quality noting that
    refinement did not run.
    """
    gray = _to_gray(image)
    h, w = gray.shape[:2]
    image_size = (w, h)

    if calib.bull_pixel is not None and calib.twenty_pixel is not None:
        fitted = fit_rings_from_bull_and_twenty(image, calib.bull_pixel, calib.twenty_pixel)
        if fitted is not None:
            img_arr, board_arr = fitted
            k1 = calib.k1
            estimated = _estimate_k1(img_arr, board_arr, image_size)
            if abs(estimated) > 1e-6:
                k1 = estimated
            try:
                refined = calibrate_from_points(
                    img_arr,
                    board_arr,
                    image_size=image_size,
                    k1=k1,
                    bull_pixel=calib.bull_pixel,
                    twenty_pixel=calib.twenty_pixel,
                )
                refined.quality["refined"] = True
                refined.quality["refine_reason"] = "wire_fit"
                if abs(refined.k1) < 1e-12:
                    refined.quality["k1_note"] = (
                        "k1 stored as 0; radial refinement can fill it later if lens "
                        "distortion is measurable on ring wires."
                    )
                return refined
            except ValueError:
                pass

    collected_img: list[list[float]] = []
    collected_board: list[list[float]] = []
    if calib.bull_pixel is not None:
        collected_img.append([calib.bull_pixel[0], calib.bull_pixel[1]])
        collected_board.append([0.0, 0.0])
    if calib.twenty_pixel is not None:
        collected_img.append([calib.twenty_pixel[0], calib.twenty_pixel[1]])
        tx, ty = image_to_board(calib, calib.twenty_pixel[0], calib.twenty_pixel[1])
        collected_board.append([tx, ty])

    for radius in RING_RADII_MM:
        ip, bp = _sample_ring_edges(gray, calib, radius)
        collected_img.extend(ip)
        collected_board.extend(bp)

    quality = dict(calib.quality)
    if len(collected_img) < 8:
        quality["refined"] = False
        quality["refine_reason"] = "too_few_ring_edges"
        calib.quality = quality
        return calib

    img_arr = np.asarray(collected_img, dtype=np.float64)
    board_arr = np.asarray(collected_board, dtype=np.float64)
    k1 = calib.k1
    estimated = _estimate_k1(img_arr, board_arr, image_size)
    if abs(estimated) > 1e-6:
        k1 = estimated
    elif abs(calib.k1) < 1e-12:
        k1 = 0.0

    try:
        refined = calibrate_from_points(
            img_arr,
            board_arr,
            image_size=image_size,
            k1=k1,
            bull_pixel=calib.bull_pixel,
            twenty_pixel=calib.twenty_pixel,
        )
    except ValueError:
        quality["refined"] = False
        quality["refine_reason"] = "homography_failed"
        calib.quality = quality
        return calib

    old_rms = (calib.quality or {}).get("rms_mm")
    new_rms = refined.quality.get("rms_mm")
    if old_rms is not None and new_rms is not None and new_rms > old_rms + 0.75:
        quality["refined"] = False
        quality["refine_reason"] = "rms_worsened"
        quality["refine_rms_mm"] = new_rms
        calib.quality = quality
        return calib

    refined.quality["refined"] = True
    refined.quality["refine_reason"] = "ok"
    if abs(refined.k1) < 1e-12:
        refined.quality["k1_note"] = (
            "k1 stored as 0; radial refinement can fill it later if lens "
            "distortion is measurable on ring wires."
        )
    return refined


def save_calibration(calib: Calibration, path: str | Path) -> None:
    payload = {
        "image_size": [int(calib.image_size[0]), int(calib.image_size[1])],
        "homography": np.asarray(calib.homography, dtype=float).tolist(),
        "k1": float(calib.k1),
        "bull_pixel": list(calib.bull_pixel) if calib.bull_pixel else None,
        "twenty_pixel": list(calib.twenty_pixel) if calib.twenty_pixel else None,
        "quality": calib.quality,
        "k1_note": (
            "k1=0 means radial distortion was not estimated; refinement can "
            "fill it later. Homography is always undistorted-pixel → board mm."
        ),
    }
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def load_calibration(path: str | Path) -> Calibration:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return Calibration(
        image_size=tuple(data["image_size"]),
        homography=np.asarray(data["homography"], dtype=np.float64),
        k1=float(data.get("k1", 0.0)),
        bull_pixel=tuple(data["bull_pixel"]) if data.get("bull_pixel") else None,
        twenty_pixel=tuple(data["twenty_pixel"]) if data.get("twenty_pixel") else None,
        quality=dict(data.get("quality") or {}),
    )


def board_mask(calib: Calibration, shape: tuple[int, int], radius_mm: float = BOARD_MASK_RADIUS_MM) -> np.ndarray:
    """Boolean mask of pixels whose board map lies within ``radius_mm``."""
    h, w = shape[:2]
    mask = np.zeros((h, w), dtype=np.uint8)
    # Sample a grid then fill a convex hull of in-radius pixels for speed.
    step = 4
    pts = []
    for y in range(0, h, step):
        for x in range(0, w, step):
            bx, by = image_to_board(calib, float(x), float(y))
            if math.hypot(bx, by) <= radius_mm:
                pts.append([x, y])
    if len(pts) < 3:
        mask[:] = 255
        return mask
    hull = cv2.convexHull(np.asarray(pts, dtype=np.int32))
    cv2.fillConvexPoly(mask, hull, 255)
    return mask
