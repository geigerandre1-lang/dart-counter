"""Scheibe: lokaler Dartboard-Kamera-Scorer."""

from scheibe.fusion import FusionResult, fuse_tips, intersect_lines
from scheibe.geometry import (
    boundary_distance_mm,
    point_from_polar,
    polar,
    segment_number,
)
from scheibe.scoring import Score, score_point

__version__ = "0.1.0"

__all__ = [
    "FusionResult",
    "Score",
    "__version__",
    "boundary_distance_mm",
    "fuse_tips",
    "intersect_lines",
    "point_from_polar",
    "polar",
    "score_point",
    "segment_number",
]
