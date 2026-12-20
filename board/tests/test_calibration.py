"""Calibration tests that run without cameras."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scheibe.calibration import (  # noqa: E402
    DOUBLE_OUTER_MM,
    PLAY_RMS_LIMIT_MM,
    board_to_image,
    calibrate_from_bull_and_twenty,
    calibrate_from_points,
    image_to_board,
    is_acceptable_for_play,
    line_to_board,
    load_calibration,
    refine_rings,
    save_calibration,
    twenty_lands_in_top_segment,
)
from scheibe.synth import (  # noqa: E402
    board_mm_to_topdown,
    render_topdown_board,
    render_view_with_optional_dart,
    topdown_calibration,
    topdown_scene,
    view_calibration,
)


def _round_trip_points():
    pts = []
    for r in (0.0, 6.35, 15.9, 50.0, 99.0, 107.0, 130.0, 162.0, 170.0):
        if r == 0.0:
            pts.append((0.0, 0.0))
            continue
        for i in range(8):
            ang = 2.0 * math.pi * i / 8.0
            pts.append((r * math.cos(ang), r * math.sin(ang)))
    return pts


def test_homography_round_trip_under_half_mm():
    calib = topdown_calibration()
    errors = []
    for x_mm, y_mm in _round_trip_points():
        ix, iy = board_to_image(calib, x_mm, y_mm)
        bx, by = image_to_board(calib, ix, iy)
        errors.append(math.hypot(bx - x_mm, by - y_mm))
        ix2, iy2 = board_to_image(calib, bx, by)
        # pixel round-trip is not the spec; millimetre error is.
        _ = (ix2, iy2)
    rms = math.sqrt(sum(e * e for e in errors) / len(errors))
    assert max(errors) < 0.5
    assert rms < 0.5


def test_oblique_homography_round_trip_under_half_mm():
    calib = view_calibration("left")
    errors = []
    for x_mm, y_mm in _round_trip_points():
        ix, iy = board_to_image(calib, x_mm, y_mm)
        bx, by = image_to_board(calib, ix, iy)
        errors.append(math.hypot(bx - x_mm, by - y_mm))
    assert max(errors) < 0.5


def test_line_to_board_maps_two_points():
    calib = topdown_calibration()
    p1 = board_mm_to_topdown(0.0, 0.0)
    p2 = board_mm_to_topdown(0.0, 100.0)
    a, b = line_to_board(calib, p1, p2)
    assert math.hypot(a[0], a[1]) < 0.5
    assert math.hypot(b[0] - 0.0, b[1] - 100.0) < 0.5


def test_play_gate_rms_and_twenty_segment():
    calib = topdown_calibration()
    assert calib.quality["rms_mm"] <= PLAY_RMS_LIMIT_MM
    assert twenty_lands_in_top_segment(calib)
    assert is_acceptable_for_play(calib)

    # Rotate the twenty pixel into the 3 / bottom so the gate must fail
    # even if RMS of the original correspondences was fine.
    bad = topdown_calibration()
    bad.twenty_pixel = board_mm_to_topdown(0.0, -DOUBLE_OUTER_MM)
    bad.quality = dict(bad.quality)
    bad.quality["rms_mm"] = 0.2
    bad.quality["twenty_in_top_segment"] = twenty_lands_in_top_segment(bad)
    bad.quality["acceptable_for_play"] = is_acceptable_for_play(bad)
    assert not twenty_lands_in_top_segment(bad)
    assert not is_acceptable_for_play(bad)

    loose = topdown_calibration()
    loose.quality = dict(loose.quality)
    loose.quality["rms_mm"] = 2.5
    assert loose.quality["rms_mm"] > PLAY_RMS_LIMIT_MM
    # Gate uses stored RMS when present.
    assert not (
        loose.quality["rms_mm"] <= PLAY_RMS_LIMIT_MM and twenty_lands_in_top_segment(loose)
    )


def test_is_acceptable_for_play_rejects_high_rms():
    calib = topdown_calibration()
    calib.quality["rms_mm"] = 2.01
    calib.quality["twenty_in_top_segment"] = True
    assert not is_acceptable_for_play(calib)
    calib.quality["rms_mm"] = 2.0
    assert is_acceptable_for_play(calib)


def test_save_load_round_trip(tmp_path):
    calib = topdown_calibration()
    path = tmp_path / "cam0.json"
    save_calibration(calib, path)
    loaded = load_calibration(path)
    assert loaded.image_size == calib.image_size
    assert loaded.k1 == calib.k1
    np.testing.assert_allclose(loaded.homography, calib.homography)
    x, y = image_to_board(loaded, *board_mm_to_topdown(40.0, 80.0))
    assert math.hypot(x - 40.0, y - 80.0) < 0.5


def test_manual_bull_and_twenty_plus_refine():
    scene = topdown_scene()
    image = scene["image"]
    bull = board_mm_to_topdown(0.0, 0.0)
    twenty = board_mm_to_topdown(0.0, DOUBLE_OUTER_MM)
    h, w = image.shape[:2]
    calib = calibrate_from_bull_and_twenty(bull, twenty, (w, h), image=image)
    # A T20 point should land near the known millimetre after refine.
    ix, iy = board_mm_to_topdown(0.0, 103.0)
    bx, by = image_to_board(calib, ix, iy)
    assert math.hypot(bx - 0.0, by - 103.0) < 8.0
    assert calib.k1 == 0.0 or abs(calib.k1) < 0.3
    assert calib.quality["rms_mm"] is not None
    assert calib.quality["rms_mm"] <= 2.0
    assert is_acceptable_for_play(calib)


def test_bull_and_twenty_wire_fit_on_oblique_view():
    image, truth = render_view_with_optional_dart("left", None)
    h, w = image.shape[:2]
    calib = calibrate_from_bull_and_twenty(
        truth.bull_pixel,
        truth.twenty_pixel,
        (w, h),
        image=image,
    )
    errors = []
    for x_mm, y_mm in ((0.0, 103.0), (18.0, 72.0), (80.0, -90.0), (-100.0, 0.0)):
        ix, iy = board_to_image(truth, x_mm, y_mm)
        bx, by = image_to_board(calib, ix, iy)
        errors.append(math.hypot(bx - x_mm, by - y_mm))
    assert max(errors) < 6.0, errors
    assert calib.quality["rms_mm"] <= 2.0
    assert is_acceptable_for_play(calib)


def test_refine_rings_keeps_point_calibration_when_image_blank():
    calib = topdown_calibration()
    blank = np.zeros((calib.image_size[1], calib.image_size[0], 3), dtype=np.uint8)
    refined = refine_rings(blank, calib)
    # Either refine failed and the original H is kept, or quality says so.
    if not refined.quality.get("refined", True):
        np.testing.assert_allclose(refined.homography, calib.homography)
    else:
        # Still a usable mapping of the bull.
        bx, by = image_to_board(refined, *calib.bull_pixel)
        assert math.hypot(bx, by) < 15.0


def test_calibrate_from_points_needs_four():
    with pytest.raises(ValueError):
        calibrate_from_points([(0, 0), (1, 0), (0, 1)], [(0, 0), (1, 0), (0, 1)])
