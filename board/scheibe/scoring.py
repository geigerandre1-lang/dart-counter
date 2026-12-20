"""Map a board-plane tip to a dart score.

The returned bed is always the geometrically nearer scoring region. When the
tip sits on a wire the two neighbouring beds are equally near; the call then
follows the half-open edge convention in :mod:`scheibe.geometry` and is
flagged uncertain so a league match can refuse auto-accept.
"""

from __future__ import annotations

from dataclasses import dataclass

from scheibe.geometry import (
    DOUBLE_INNER_RADIUS_MM,
    DOUBLE_OUTER_RADIUS_MM,
    INNER_BULL_RADIUS_MM,
    OUTER_BULL_RADIUS_MM,
    TREBLE_INNER_RADIUS_MM,
    TREBLE_OUTER_RADIUS_MM,
    boundary_distance_mm,
    polar,
    segment_number,
)

# Tips this close to a bed edge count as "on the wire" when uncertainty is 0.
_ON_BOUNDARY_MM = 1e-6


@dataclass(frozen=True)
class Score:
    """One dart as understood by the dart-counter match engine.

    * miss: ``segment=0``, ``multiplier=1``, ``name="Miss"``, ``points=0``
    * numbered bed: ``segment`` 1–20, ``multiplier`` 1/2/3, names ``S5`` /
      ``D16`` / ``T20``
    * outer bull: ``segment=25``, ``multiplier=1``, ``name="Bull"``, 25
    * inner bull: ``segment=25``, ``multiplier=2``, ``name="DBull"``, 50
    """

    segment: int
    multiplier: int
    name: str
    points: int
    x_mm: float
    y_mm: float
    radius_mm: float
    uncertain: bool
    boundary_distance_mm: float


def _name_and_points(segment: int, multiplier: int) -> tuple[str, int]:
    if segment == 0:
        return "Miss", 0
    if segment == 25:
        if multiplier == 2:
            return "DBull", 50
        return "Bull", 25
    prefix = {1: "S", 2: "D", 3: "T"}[multiplier]
    return f"{prefix}{segment}", segment * multiplier


def _bed_for_radius(radius_mm: float, angle_deg: float) -> tuple[int, int]:
    """Return ``(segment, multiplier)`` for a tip at this polar location.

    Radial edges are half-open toward the outside: a tip exactly on 6.35 mm
    scores as outer bull, exactly on 15.9 mm as the inner single, and so on.
    A tip exactly on 170.0 mm is a miss. Combined with the segment-wire rule
    in :func:`scheibe.geometry.segment_number`, every point still maps to one
    real bed; nothing is invented.
    """
    if radius_mm < INNER_BULL_RADIUS_MM:
        return 25, 2
    if radius_mm < OUTER_BULL_RADIUS_MM:
        return 25, 1
    if radius_mm >= DOUBLE_OUTER_RADIUS_MM:
        return 0, 1

    segment = segment_number(angle_deg)
    if radius_mm < TREBLE_INNER_RADIUS_MM:
        return segment, 1
    if radius_mm < TREBLE_OUTER_RADIUS_MM:
        return segment, 3
    if radius_mm < DOUBLE_INNER_RADIUS_MM:
        return segment, 1
    return segment, 2


def _is_uncertain(distance_mm: float, uncertainty_mm: float) -> bool:
    band = max(float(uncertainty_mm), 0.0)
    if band == 0.0:
        return distance_mm <= _ON_BOUNDARY_MM
    return distance_mm <= band


def score_point(x: float, y: float, uncertainty_mm: float = 0.0) -> Score:
    """Score a tip at board coordinates ``(x, y)``.

    ``uncertain`` is true when the tip lies within ``uncertainty_mm`` of a
    scoring boundary. With zero uncertainty the flag is set only when the tip
    is on a boundary (within 1e-6 mm). The geometric bed is still returned.
    """
    radius_mm, angle_deg = polar(x, y)
    distance = boundary_distance_mm(x, y)
    segment, multiplier = _bed_for_radius(radius_mm, angle_deg)
    name, points = _name_and_points(segment, multiplier)
    return Score(
        segment=segment,
        multiplier=multiplier,
        name=name,
        points=points,
        x_mm=float(x),
        y_mm=float(y),
        radius_mm=radius_mm,
        uncertain=_is_uncertain(distance, uncertainty_mm),
        boundary_distance_mm=distance,
    )
