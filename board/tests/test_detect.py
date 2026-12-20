"""Detection and camera-helper tests that run without real cameras."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scheibe.cameras import CameraCapture, CameraError, list_cameras, mjpeg_fourcc  # noqa: E402
from scheibe.detect import classify_change, diff_mask, find_dart_axis, looks_like_empty  # noqa: E402
from scheibe.synth import (  # noqa: E402
    point_line_distance_mm,
    render_view_with_optional_dart,
    three_oblique_views,
    topdown_scene,
)


KNOWN_TIP = (18.0, 72.0)  # inside the 20 / triple area, not on a wire centre only


def test_mjpeg_fourcc_helper_returns_mjpg():
    assert mjpeg_fourcc() == "MJPG"


def test_list_cameras_returns_a_list():
    cams = list_cameras()
    assert isinstance(cams, list)


def test_missing_camera_raises_clear_error():
    with pytest.raises(CameraError, match="not found"):
        CameraCapture("/dev/video-does-not-exist-scheibe")
    with pytest.raises(CameraError, match="not found"):
        CameraCapture(99)


def test_empty_frame_classifies_as_empty():
    scene = topdown_scene()
    mask = diff_mask(scene["reference"], scene["reference"])
    assert classify_change(mask) == "empty"
    assert looks_like_empty(scene["reference"], scene["reference"])


def test_large_rectangle_classifies_as_hand():
    scene = topdown_scene()
    frame = scene["reference"].copy()
    h, w = frame.shape[:2]
    cv2.rectangle(frame, (w // 4, h // 4), (3 * w // 4, 3 * h // 4), (0, 0, 255), -1)
    mask = diff_mask(scene["reference"], frame)
    assert classify_change(mask) == "hand"
    assert find_dart_axis(scene["reference"], frame, scene["calib"]) is None


@pytest.mark.parametrize(
    "tip",
    [KNOWN_TIP, (0.0, 103.0), (0.0, 0.0), (-40.0, 20.0), (80.0, -90.0)],
)
def test_topdown_dart_tip_within_8mm(tip):
    empty = topdown_scene()
    dart = topdown_scene(tip)
    obs = find_dart_axis(empty["image"], dart["image"], dart["calib"])
    assert obs is not None
    assert obs.board_line is not None
    from scheibe.calibration import image_to_board

    tip_mm = image_to_board(dart["calib"], obs.tip_pixel[0], obs.tip_pixel[1])
    err = math.hypot(tip_mm[0] - tip[0], tip_mm[1] - tip[1])
    assert err < 8.0, f"top-down tip error {err:.2f} mm at {tip}"
    dist = point_line_distance_mm(tip, obs.board_line[0], obs.board_line[1])
    assert dist < 8.0


@pytest.mark.parametrize("tip", [KNOWN_TIP, (0.0, 103.0), (-40.0, 20.0)])
def test_oblique_axis_passes_within_6mm_of_true_tip(tip):
    for kind in ("left", "right", "low"):
        reference, calib = render_view_with_optional_dart(kind, None)
        frame, calib = render_view_with_optional_dart(kind, tip)
        obs = find_dart_axis(reference, frame, calib)
        assert obs is not None, f"no dart on {kind} view at {tip}"
        assert obs.board_line is not None
        dist = point_line_distance_mm(tip, obs.board_line[0], obs.board_line[1])
        assert dist < 6.0, f"{kind} axis distance {dist:.2f} mm at {tip}"


def test_three_oblique_fixture_shapes():
    views = three_oblique_views(KNOWN_TIP)
    assert len(views) == 3
    for view in views:
        assert view["image"].shape[1] == 1280
        assert view["image"].shape[0] == 720


def test_classify_dart_on_synthetic_difference():
    empty = topdown_scene()
    dart = topdown_scene(KNOWN_TIP)
    mask = diff_mask(empty["image"], dart["image"])
    kind = classify_change(mask)
    assert kind == "dart"
