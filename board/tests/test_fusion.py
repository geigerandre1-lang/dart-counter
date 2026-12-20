"""Multi-camera line intersection and tip clustering."""

from __future__ import annotations

import math

from scheibe.fusion import fuse_tips, intersect_lines


def test_three_lines_intersect_near_known_point():
    target = (10.0, 20.0)
    lines = [
        ((0.0, 20.0), (30.0, 20.0)),
        ((10.0, 0.0), (10.0, 40.0)),
        ((0.0, 10.0), (20.0, 30.0)),
        {"point": target, "direction": (1.0, 1.0)},
    ]
    result = intersect_lines(lines[:3])
    assert result.ok is True
    assert result.used_count == 3
    assert result.point is not None
    assert math.hypot(result.point[0] - target[0], result.point[1] - target[1]) < 1e-6
    assert result.residual_mm < 1e-6
    assert result.angle_deg >= 20.0


def test_nearly_parallel_lines_are_refused():
    lines = [
        ((0.0, 0.0), (100.0, 0.0)),
        ((0.0, 1.0), (100.0, 1.5)),
    ]
    result = intersect_lines(lines)
    assert result.ok is False
    assert result.angle_deg < 20.0
    assert "20" in result.reason


def test_two_agreeing_tips_drop_outlier():
    tips = [
        (10.0, 20.0),
        (10.4, 20.3),
        (80.0, -40.0),
    ]
    result = fuse_tips(tips, max_spread_mm=12.0)
    assert result.ok is True
    assert result.used_count == 2
    assert result.point is not None
    assert abs(result.point[0] - 10.2) < 0.05
    assert abs(result.point[1] - 20.15) < 0.05


def test_one_tip_only_is_refused():
    result = fuse_tips([(10.0, 20.0)])
    assert result.ok is False
    assert result.point == (10.0, 20.0)
    assert result.used_count == 1
    assert result.reason


def test_fewer_than_two_lines_are_refused():
    result = intersect_lines([((0.0, 0.0), (1.0, 0.0))])
    assert result.ok is False
    assert result.used_count == 1


def test_high_line_residual_is_refused():
    # Two lines cross at the origin; a third misses by well over 8 mm.
    lines = [
        ((-20.0, 0.0), (20.0, 0.0)),
        ((0.0, -20.0), (0.0, 20.0)),
        ((-20.0, 24.0), (20.0, 24.0)),
    ]
    result = intersect_lines(lines)
    assert result.ok is False
    assert result.residual_mm > 8.0
