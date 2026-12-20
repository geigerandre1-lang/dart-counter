"""Scoring and geometry checks for a regulation dartboard."""

from __future__ import annotations

import math

from scheibe.geometry import (
    DOUBLE_INNER_RADIUS_MM,
    DOUBLE_OUTER_RADIUS_MM,
    INNER_BULL_RADIUS_MM,
    OUTER_BULL_RADIUS_MM,
    TREBLE_INNER_RADIUS_MM,
    TREBLE_OUTER_RADIUS_MM,
    point_from_polar,
    polar,
    segment_number,
)
from scheibe.scoring import score_point


def test_polar_and_point_from_polar_round_trip():
    x, y = point_from_polar(103.4, 0.0)
    radius, angle = polar(x, y)
    assert math.isclose(radius, 103.4)
    assert math.isclose(angle, 0.0, abs_tol=1e-9)
    x, y = point_from_polar(80.0, 90.0)
    assert math.isclose(x, 80.0)
    assert math.isclose(y, 0.0, abs_tol=1e-9)


def test_segment_centres():
    assert segment_number(0.0) == 20
    assert segment_number(90.0) == 6
    assert segment_number(180.0) == 3
    assert segment_number(270.0) == 11


def test_bull_centre_is_double_bull():
    score = score_point(0.0, 0.0)
    assert score.segment == 25
    assert score.multiplier == 2
    assert score.name == "DBull"
    assert score.points == 50
    assert score.uncertain is False


def test_just_inside_inner_bull_is_dbull():
    x, y = point_from_polar(INNER_BULL_RADIUS_MM - 0.01, 0.0)
    score = score_point(x, y)
    assert score.name == "DBull"
    assert score.points == 50


def test_just_outside_inner_bull_is_bull():
    x, y = point_from_polar(INNER_BULL_RADIUS_MM + 0.01, 40.0)
    score = score_point(x, y)
    assert score.segment == 25
    assert score.multiplier == 1
    assert score.name == "Bull"
    assert score.points == 25


def test_t20_d20_s20_and_miss():
    t20_r = 0.5 * (TREBLE_INNER_RADIUS_MM + TREBLE_OUTER_RADIUS_MM)
    d20_r = 0.5 * (DOUBLE_INNER_RADIUS_MM + DOUBLE_OUTER_RADIUS_MM)
    s20_r = 0.5 * (OUTER_BULL_RADIUS_MM + TREBLE_INNER_RADIUS_MM)

    t20 = score_point(*point_from_polar(t20_r, 0.0))
    assert t20.name == "T20"
    assert t20.segment == 20
    assert t20.multiplier == 3
    assert t20.points == 60

    d20 = score_point(*point_from_polar(d20_r, 0.0))
    assert d20.name == "D20"
    assert d20.multiplier == 2
    assert d20.points == 40

    s20 = score_point(*point_from_polar(s20_r, 0.0))
    assert s20.name == "S20"
    assert s20.multiplier == 1
    assert s20.points == 20

    miss = score_point(*point_from_polar(DOUBLE_OUTER_RADIUS_MM + 5.0, 0.0))
    assert miss.segment == 0
    assert miss.name == "Miss"
    assert miss.points == 0


def test_cardinal_segments():
    radius = 50.0
    bottom = score_point(*point_from_polar(radius, 180.0))
    right = score_point(*point_from_polar(radius, 90.0))
    left = score_point(*point_from_polar(radius, 270.0))
    assert bottom.segment == 3
    assert bottom.name == "S3"
    assert right.segment == 6
    assert right.name == "S6"
    assert left.segment == 11
    assert left.name == "S11"


def test_near_t20_wire_with_uncertainty_is_uncertain():
    # 1 mm inside the T20 / outer-single wire, uncertainty 2 mm.
    radius = TREBLE_OUTER_RADIUS_MM - 1.0
    score = score_point(*point_from_polar(radius, 0.0), uncertainty_mm=2.0)
    assert score.name == "T20"
    assert score.boundary_distance_mm <= 1.0 + 1e-9
    assert score.uncertain is True

    inner = score_point(
        *point_from_polar(TREBLE_INNER_RADIUS_MM + 1.0, 0.0),
        uncertainty_mm=2.0,
    )
    assert inner.name == "T20"
    assert inner.uncertain is True


def test_middle_of_s20_with_small_uncertainty_is_certain():
    radius = 0.5 * (OUTER_BULL_RADIUS_MM + TREBLE_INNER_RADIUS_MM)
    score = score_point(*point_from_polar(radius, 0.0), uncertainty_mm=0.4)
    assert score.name == "S20"
    assert score.boundary_distance_mm > 0.4
    assert score.uncertain is False


def test_dbull_name_and_points_match_counter_convention():
    score = score_point(0.0, 0.0)
    assert score.segment == 25
    assert score.multiplier == 2
    assert score.name == "DBull"
    assert score.points == 50


def test_zero_uncertainty_is_certain_off_the_wire():
    score = score_point(*point_from_polar(50.0, 0.0), uncertainty_mm=0.0)
    assert score.uncertain is False


def test_on_inner_bull_wire_is_uncertain_with_zero_uncertainty():
    score = score_point(*point_from_polar(INNER_BULL_RADIUS_MM, 0.0))
    assert score.boundary_distance_mm <= 1e-6
    assert score.uncertain is True
    # Half-open outer edge: the 6.35 mm circle scores as outer bull.
    assert score.name == "Bull"
