"""Dartboard plane geometry for WDF regulation boards.

Board coordinates: origin at the bull centre, +x to the right, +y toward the
20, millimetres.

Scoring radii below are the *bed edges* (the scoring side of each ring), not
the wire centre-lines. A nominal spider wire is 1.6 mm thick; half of that
width is a manufacturing uncertainty, not a scoring boundary. Callers that
need a safety band should pass that uncertainty into scoring rather than
shifting these radii.

Dimensions from the World Darts Federation Playing and Tournament Rules,
2018, rule 4.01 (wire / bristle boards):

* double ring outside edge radius 170.0 mm (board scoring diameter 340 mm)
* treble ring outside edge radius 107.4 mm
* double and treble bed width 8.0 mm, so double inner edge 162.0 mm and
  treble inner edge 99.4 mm
* inner bull ("bull's eye") inside diameter 12.7 mm → radius 6.35 mm
* outer bull inside diameter 31.8 mm → radius 15.9 mm
* twenty equal segments of 18°, numbered clockwise from the top:
  20, 1, 18, 4, 13, 6, 10, 15, 2, 17, 3, 19, 7, 16, 8, 11, 14, 9, 12, 5
* the 20 is centred on +y
"""

from __future__ import annotations

import math
from typing import Sequence

# --- WDF 2018 rule 4.01 bed edges (mm) ---------------------------------------

DOUBLE_OUTER_RADIUS_MM = 170.0
DOUBLE_INNER_RADIUS_MM = 162.0
TREBLE_OUTER_RADIUS_MM = 107.4
TREBLE_INNER_RADIUS_MM = 99.4
OUTER_BULL_RADIUS_MM = 15.9
INNER_BULL_RADIUS_MM = 6.35

# Nominal spider wire thickness. Not used as a scoring edge; documented so
# later camera code can treat half of this as a lower bound on uncertainty.
WIRE_THICKNESS_MM = 1.6

SEGMENT_ANGLE_DEG = 18.0
# Clockwise from the 20, which sits on +y.
SEGMENT_ORDER: tuple[int, ...] = (
    20, 1, 18, 4, 13, 6, 10, 15, 2, 17, 3, 19, 7, 16, 8, 11, 14, 9, 12, 5,
)

# Ring edges that bound a scoring bed, from the bull outward.
RING_EDGE_RADII_MM: tuple[float, ...] = (
    INNER_BULL_RADIUS_MM,
    OUTER_BULL_RADIUS_MM,
    TREBLE_INNER_RADIUS_MM,
    TREBLE_OUTER_RADIUS_MM,
    DOUBLE_INNER_RADIUS_MM,
    DOUBLE_OUTER_RADIUS_MM,
)

# Segment wires run from the outer bull out to the outer double. Inside the
# outer bull the twenty beds share the two circular bull beds, so a spider
# wire is not a scoring boundary there.
_WIRE_INNER_RADIUS_MM = OUTER_BULL_RADIUS_MM
_WIRE_OUTER_RADIUS_MM = DOUBLE_OUTER_RADIUS_MM


def polar(x: float, y: float) -> tuple[float, float]:
    """Return ``(radius_mm, angle_deg_clockwise_from_top)``.

    Angle 0° is +y (the 20), 90° is +x (the 6), 180° is −y (the 3), 270° is
    −x (the 11). The origin reports angle 0°.
    """
    radius = math.hypot(x, y)
    if radius == 0.0:
        return 0.0, 0.0
    # atan2(x, y): 0 at +y, increasing clockwise toward +x.
    angle = math.degrees(math.atan2(x, y))
    if angle < 0.0:
        angle += 360.0
    return radius, angle


def point_from_polar(radius_mm: float, angle_deg: float) -> tuple[float, float]:
    """Inverse of :func:`polar`. Angle is degrees clockwise from +y."""
    radians = math.radians(angle_deg)
    return radius_mm * math.sin(radians), radius_mm * math.cos(radians)


def segment_number(angle_deg: float) -> int:
    """Map a clockwise-from-top angle to the segment number 1–20.

    The 20 occupies (−9°, +9°). A tip that falls exactly on a segment wire is
    assigned to the clockwise neighbour of that wire (the wire at +9° belongs
    to the 1). Scoring still marks such a tip uncertain.
    """
    wrapped = angle_deg % 360.0
    # Shift so the 20's clockwise-open interval starts at 0°.
    shifted = (wrapped + SEGMENT_ANGLE_DEG / 2.0) % 360.0
    index = int(shifted // SEGMENT_ANGLE_DEG) % 20
    return SEGMENT_ORDER[index]


def _wire_angles_deg() -> tuple[float, ...]:
    """Angles of the twenty segment wires, clockwise from +y."""
    # Wires sit on the segment edges: 9°, 27°, …, 351°.
    half = SEGMENT_ANGLE_DEG / 2.0
    return tuple(half + i * SEGMENT_ANGLE_DEG for i in range(20))


_WIRE_ANGLES_DEG = _wire_angles_deg()


def _distance_to_wire_mm(x: float, y: float, angle_deg: float) -> float:
    """Distance from ``(x, y)`` to one finite segment wire."""
    ux, uy = point_from_polar(1.0, angle_deg)
    projection = x * ux + y * uy
    if projection < _WIRE_INNER_RADIUS_MM:
        wx, wy = point_from_polar(_WIRE_INNER_RADIUS_MM, angle_deg)
        return math.hypot(x - wx, y - wy)
    if projection > _WIRE_OUTER_RADIUS_MM:
        wx, wy = point_from_polar(_WIRE_OUTER_RADIUS_MM, angle_deg)
        return math.hypot(x - wx, y - wy)
    # Perpendicular distance to the supporting line.
    return abs(x * uy - y * ux)


def _nearest_wire_distance_mm(x: float, y: float) -> float:
    return min(_distance_to_wire_mm(x, y, angle) for angle in _WIRE_ANGLES_DEG)


def _nearest_ring_distance_mm(radius_mm: float, edges: Sequence[float]) -> float:
    return min(abs(radius_mm - edge) for edge in edges)


def boundary_distance_mm(x: float, y: float) -> float:
    """Distance to the nearest scoring boundary, in millimetres.

    Boundaries are the six ring edges and, outside the outer bull, the twenty
    segment wires. Inside the outer bull only the inner-bull and outer-bull
    circles count: every angle there still scores as bull or double bull.

    Outside the double the outer-double circle is always a boundary. Segment
    wires are included only as the finite spider from the outer bull to the
    outer double, so a miss far outside returns the distance to the 170 mm
    circle rather than a vanishing distance to an imaginary wire extension.
    """
    radius, _angle = polar(x, y)

    if radius <= OUTER_BULL_RADIUS_MM:
        return _nearest_ring_distance_mm(
            radius, (INNER_BULL_RADIUS_MM, OUTER_BULL_RADIUS_MM)
        )

    # Finite spider wires end on the 170 mm circle, so a miss far outside
    # is nearest to that circle, while a miss just outside a double still
    # sees the neighbouring segment wire.
    ring_distance = _nearest_ring_distance_mm(radius, RING_EDGE_RADII_MM)
    wire_distance = _nearest_wire_distance_mm(x, y)
    return min(ring_distance, wire_distance)
