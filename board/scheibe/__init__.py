"""Pure geometry, scoring, and multi-camera fusion for a dartboard."""

from scheibe.fusion import FusionResult, fuse_tips, intersect_lines
from scheibe.geometry import (
    boundary_distance_mm,
    point_from_polar,
    polar,
    segment_number,
)
from scheibe.scoring import Score, score_point

__all__ = [
    "FusionResult",
    "Score",
    "boundary_distance_mm",
    "fuse_tips",
    "intersect_lines",
    "point_from_polar",
    "polar",
    "score_point",
    "segment_number",
]
