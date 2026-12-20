"""Per-camera dart observations from frame differencing.

Pipeline
--------
1. Difference the settled frame against the empty-board (or previous)
   reference.
2. Drop motion outside the board mask (~185 mm once calibrated). Before
   calibration the full frame is used, but huge blobs are rejected.
3. A large changed area is a hand / takeout, not a dart.
4. Fit the dart axis. Prefer the thin end as the tip when the flight is
   visible; otherwise take the endpoint closer to the bull.
5. Map the axis through calibration onto the board plane as a line.
   This module does not fuse cameras or decide the score.

Thresholds (tuned on the synthetic WDF-like fixture)
---------------------------------------------------
* ``DIFF_BLUR_KSIZE`` 5, ``DIFF_THRESHOLD`` 16 — catch a dark dart on a
  dark bed after blur, while still ignoring mild compression noise.
* ``EMPTY_FRACTION`` 0.00004 — below this the board is unchanged. A thin
  dart is only a few hundred pixels; on 1280×720 that is well under 0.2 %
  of the frame, so the empty cut must sit far below the dart area.
* ``HAND_FRACTION`` 0.055 — changed-pixel fraction at or above this is a
  hand / takeout. A synthetic dart covers well under 1 % of the frame; a
  palm-sized rectangle on the top-down fixture covers more than 20 %.
* ``MAX_UNCALIBRATED_BLOB_FRACTION`` 0.12 — reject huge blobs before a
  board mask exists.
* ``LOOKS_EMPTY_FRACTION`` 0.0008 — takeout when the frame returns this
  close to the empty-board reference after a hand-sized change.
* ``FLIGHT_WIDTH_RATIO`` 1.35 — width at one end must exceed the other
  by this factor before the thin end is trusted as the tip.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

from .calibration import (
    BOARD_MASK_RADIUS_MM,
    Calibration,
    board_mask,
    image_to_board,
    line_to_board,
)

DIFF_BLUR_KSIZE = 5
DIFF_THRESHOLD = 16
EMPTY_FRACTION = 0.00004
HAND_FRACTION = 0.055
MIN_DART_PIXELS = 35
MAX_UNCALIBRATED_BLOB_FRACTION = 0.12
LOOKS_EMPTY_FRACTION = 0.0008
FLIGHT_WIDTH_RATIO = 1.35
MORPH_KERNEL = 3


@dataclass
class DartObservation:
    tip_pixel: tuple[float, float]
    axis_pixels: tuple[tuple[float, float], tuple[float, float]]
    board_line: tuple[tuple[float, float], tuple[float, float]] | None
    confidence: float
    reason: str


def _to_gray(image: np.ndarray) -> np.ndarray:
    if image.ndim == 2:
        gray = image
    else:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    return gray


def diff_mask(reference: np.ndarray, frame: np.ndarray) -> np.ndarray:
    """Binary mask of pixels that changed between reference and frame."""
    if reference.shape[:2] != frame.shape[:2]:
        raise ValueError("reference and frame must have the same height and width")
    ref = _to_gray(reference)
    cur = _to_gray(frame)
    k = DIFF_BLUR_KSIZE if DIFF_BLUR_KSIZE % 2 == 1 else DIFF_BLUR_KSIZE + 1
    ref_b = cv2.GaussianBlur(ref, (k, k), 0)
    cur_b = cv2.GaussianBlur(cur, (k, k), 0)
    delta = cv2.absdiff(ref_b, cur_b)
    _, mask = cv2.threshold(delta, DIFF_THRESHOLD, 255, cv2.THRESH_BINARY)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (MORPH_KERNEL, MORPH_KERNEL))
    # Close first so a thin shaft stays joined to the thicker flight.
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    return mask


def _changed_fraction(mask: np.ndarray, region: np.ndarray | None = None) -> float:
    if region is None:
        total = mask.size
        changed = int(cv2.countNonZero(mask))
    else:
        total = int(cv2.countNonZero(region))
        if total == 0:
            total = mask.size
            changed = int(cv2.countNonZero(mask))
        else:
            changed = int(cv2.countNonZero(cv2.bitwise_and(mask, region)))
    return changed / float(total)


def classify_change(mask: np.ndarray) -> str:
    """Classify a difference mask as empty, dart, hand, or unstable.

    Uses the changed-pixel fraction of the mask (full frame). Hand if the
    fraction is large; see module docstring for the numeric cut.
    """
    frac = _changed_fraction(mask)
    if frac < EMPTY_FRACTION:
        return "empty"
    if frac >= HAND_FRACTION:
        return "hand"

    n, labels, stats, _ = cv2.connectedComponentsWithStats((mask > 0).astype(np.uint8), connectivity=8)
    if n <= 1:
        return "unstable"
    areas = stats[1:, cv2.CC_STAT_AREA]
    largest = int(areas.max()) if len(areas) else 0
    if largest < MIN_DART_PIXELS:
        return "unstable"

    # Elongation of the largest blob: a dart is a thin line, noise is not.
    idx = 1 + int(np.argmax(areas))
    ys, xs = np.where(labels == idx)
    if len(xs) < MIN_DART_PIXELS:
        return "unstable"
    pts = np.column_stack([xs.astype(np.float64), ys.astype(np.float64)])
    if _elongation(pts) < 2.2:
        return "unstable"
    return "dart"


def looks_like_empty(reference: np.ndarray, frame: np.ndarray) -> bool:
    """True when ``frame`` is close to the empty-board reference."""
    mask = diff_mask(reference, frame)
    return _changed_fraction(mask) < LOOKS_EMPTY_FRACTION


def is_takeout(
    empty_reference: np.ndarray,
    frame: np.ndarray,
    previous_class: str | None,
) -> bool:
    """After a hand-sized change, a return to the empty board is a takeout."""
    if previous_class != "hand":
        return False
    return looks_like_empty(empty_reference, frame)


def _elongation(pts: np.ndarray) -> float:
    if len(pts) < 3:
        return 1.0
    centered = pts - pts.mean(axis=0)
    cov = centered.T @ centered / max(len(pts) - 1, 1)
    eig = np.linalg.eigvalsh(cov)
    small = max(float(eig[0]), 1e-6)
    large = max(float(eig[1]), small)
    return math.sqrt(large / small)


def _apply_board_mask(
    mask: np.ndarray,
    calib: Calibration | None,
) -> np.ndarray:
    if calib is None:
        return mask
    region = board_mask(calib, mask.shape, BOARD_MASK_RADIUS_MM)
    return cv2.bitwise_and(mask, region)


def _largest_blob(mask: np.ndarray) -> np.ndarray | None:
    n, labels, stats, _ = cv2.connectedComponentsWithStats((mask > 0).astype(np.uint8), connectivity=8)
    if n <= 1:
        return None
    areas = stats[1:, cv2.CC_STAT_AREA]
    idx = 1 + int(np.argmax(areas))
    blob = np.zeros_like(mask)
    blob[labels == idx] = 255
    return blob


def _fit_axis(blob: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, float] | None:
    ys, xs = np.where(blob > 0)
    if len(xs) < MIN_DART_PIXELS:
        return None
    pts = np.column_stack([xs.astype(np.float64), ys.astype(np.float64)])
    mean = pts.mean(axis=0)
    centered = pts - mean
    cov = centered.T @ centered
    eigvals, eigvecs = np.linalg.eigh(cov)
    axis = eigvecs[:, int(np.argmax(eigvals))]
    axis = axis / (np.linalg.norm(axis) + 1e-12)
    proj = centered @ axis
    p_min = pts[int(np.argmin(proj))]
    p_max = pts[int(np.argmax(proj))]
    elong = _elongation(pts)
    return p_min, p_max, pts, elong


def _end_width(pts: np.ndarray, endpoint: np.ndarray, other: np.ndarray) -> float:
    direction = other - endpoint
    length = float(np.linalg.norm(direction))
    if length < 1e-6:
        return 1.0
    direction = direction / length
    rel = pts - endpoint
    along = rel @ direction
    # Points in the outer 22 % of the dart near this endpoint.
    span = float(along.max() - along.min())
    near = pts[along <= 0.22 * max(span, 1.0)]
    if len(near) < 4:
        near = pts[along <= 0.35 * max(span, 1.0)]
    if len(near) < 3:
        return 1.0
    perp = np.array([-direction[1], direction[0]])
    widths = (near - near.mean(axis=0)) @ perp
    return float(widths.max() - widths.min()) if len(widths) else 1.0


def _choose_tip(
    p_a: np.ndarray,
    p_b: np.ndarray,
    pts: np.ndarray,
    calib: Calibration | None,
) -> tuple[np.ndarray, np.ndarray, str]:
    width_a = _end_width(pts, p_a, p_b)
    width_b = _end_width(pts, p_b, p_a)
    thin = None
    flight_visible = False
    if width_a > 0 and width_b > 0:
        ratio = max(width_a, width_b) / max(min(width_a, width_b), 1e-3)
        if ratio >= FLIGHT_WIDTH_RATIO:
            flight_visible = True
            thin = p_a if width_a < width_b else p_b

    def dist_to_bull(p: np.ndarray) -> float:
        if calib is not None:
            bx, by = image_to_board(calib, float(p[0]), float(p[1]))
            return math.hypot(bx, by)
        if calib is None and hasattr(p, "__len__"):
            # Image centre as a stand-in before calibration.
            return 0.0
        return 0.0

    if flight_visible and thin is not None:
        other = p_b if np.allclose(thin, p_a) else p_a
        # The thin tip sits toward the board, so it is the end nearer the bull
        # when both cues agree. If the thin end is the outer one, the flight
        # was probably clipped by the board mask — fall back to the bull.
        if calib is None or dist_to_bull(thin) <= dist_to_bull(other) + 4.0:
            return thin, other, "thin_end"
    # Endpoint closer to the bull.
    if calib is not None:
        da = dist_to_bull(p_a)
        db = dist_to_bull(p_b)
        if da <= db:
            return p_a, p_b, "closer_to_bull"
        return p_b, p_a, "closer_to_bull"
    # No calibration: keep the first endpoint; caller still gets the axis.
    return p_a, p_b, "axis_only"


def find_dart_axis(
    reference: np.ndarray,
    frame: np.ndarray,
    calib: Calibration | None = None,
) -> DartObservation | None:
    """Return a per-camera dart observation, or None if no dart is present."""
    mask = diff_mask(reference, frame)
    region = None
    if calib is not None:
        mask = _apply_board_mask(mask, calib)
        region = board_mask(calib, mask.shape, BOARD_MASK_RADIUS_MM)

    frac = _changed_fraction(mask, region)
    changed_px = int(cv2.countNonZero(mask))
    if changed_px < MIN_DART_PIXELS or frac < EMPTY_FRACTION:
        return None
    if frac >= HAND_FRACTION:
        return None

    if calib is None:
        blob_frac = _changed_fraction(mask)
        if blob_frac >= MAX_UNCALIBRATED_BLOB_FRACTION:
            return None

    blob = _largest_blob(mask)
    if blob is None:
        return None
    join = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    blob = cv2.dilate(blob, join)
    blob_pixels = int(cv2.countNonZero(blob))
    frame_area = mask.shape[0] * mask.shape[1]
    if calib is None and blob_pixels / float(frame_area) >= MAX_UNCALIBRATED_BLOB_FRACTION:
        return None
    if blob_pixels < MIN_DART_PIXELS:
        return None

    fitted = _fit_axis(blob)
    if fitted is None:
        return None
    p_min, p_max, pts, elong = fitted
    if elong < 2.0:
        return None

    tip, tail, how = _choose_tip(p_min, p_max, pts, calib)
    axis = (
        (float(tip[0]), float(tip[1])),
        (float(tail[0]), float(tail[1])),
    )
    board_line = None
    if calib is not None:
        board_line = line_to_board(calib, axis[0], axis[1])

    # Confidence: elongation and a dart-like changed fraction.
    conf = 0.35
    conf += min(0.35, (elong - 2.0) * 0.08)
    if how == "thin_end":
        conf += 0.15
    if EMPTY_FRACTION * 2 < frac < HAND_FRACTION * 0.6:
        conf += 0.1
    conf = float(max(0.0, min(1.0, conf)))

    return DartObservation(
        tip_pixel=(float(tip[0]), float(tip[1])),
        axis_pixels=axis,
        board_line=board_line,
        confidence=conf,
        reason=how,
    )
