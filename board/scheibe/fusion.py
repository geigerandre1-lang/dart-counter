"""Multi-camera fusion of dart tips already mapped onto the board plane."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Iterable, Sequence

import numpy as np

# Two cameras must see the shaft from directions that actually cross.
MIN_LINE_ANGLE_DEG = 20.0
# RMS miss of the least-squares intersection, millimetres.
MAX_LINE_RESIDUAL_MM = 8.0
# Default tip-cluster diameter for independent per-camera detections.
DEFAULT_TIP_SPREAD_MM = 12.0


@dataclass(frozen=True)
class FusionResult:
    """Outcome of combining several cameras.

    ``ok`` is the auto-accept flag. A refused result may still carry a point
    so the UI can show the best estimate.
    """

    ok: bool
    point: tuple[float, float] | None
    residual_mm: float
    used_count: int
    angle_deg: float
    reason: str


def _as_xy(value: Any) -> tuple[float, float] | None:
    if value is None:
        return None
    if isinstance(value, dict):
        if "x" in value and "y" in value:
            return float(value["x"]), float(value["y"])
        if "x_mm" in value and "y_mm" in value:
            return float(value["x_mm"]), float(value["y_mm"])
        return None
    if isinstance(value, (tuple, list)) and len(value) >= 2:
        try:
            return float(value[0]), float(value[1])
        except (TypeError, ValueError):
            return None
    x = getattr(value, "x", None)
    y = getattr(value, "y", None)
    if x is not None and y is not None:
        return float(x), float(y)
    x = getattr(value, "x_mm", None)
    y = getattr(value, "y_mm", None)
    if x is not None and y is not None:
        return float(x), float(y)
    return None


def _unit_direction(dx: float, dy: float) -> tuple[float, float] | None:
    length = math.hypot(dx, dy)
    if length <= 1e-12:
        return None
    return dx / length, dy / length


def _parse_line(item: Any) -> tuple[tuple[float, float], tuple[float, float]] | None:
    """Return ``(point, unit_direction)`` or ``None`` if the line is unusable."""
    if item is None:
        return None

    point = None
    direction = None
    p1 = None
    p2 = None

    if isinstance(item, dict):
        point = _as_xy(item.get("point") or item.get("origin"))
        direction = _as_xy(item.get("direction") or item.get("dir"))
        p1 = _as_xy(item.get("p1") or item.get("a") or item.get("start"))
        p2 = _as_xy(item.get("p2") or item.get("b") or item.get("end"))
    elif isinstance(item, (tuple, list)):
        if len(item) == 2 and _as_xy(item[0]) is not None and _as_xy(item[1]) is not None:
            p1 = _as_xy(item[0])
            p2 = _as_xy(item[1])
        elif len(item) == 4:
            try:
                p1 = (float(item[0]), float(item[1]))
                # Remaining pair may be a second point or a direction; treat
                # as two points when the caller passed four coordinates of
                # two board points, which is the documented two-point form.
                p2 = (float(item[2]), float(item[3]))
            except (TypeError, ValueError):
                return None
        elif len(item) == 2:
            point = _as_xy(item[0])
            direction = _as_xy(item[1])
    else:
        p1 = _as_xy(getattr(item, "p1", None) or getattr(item, "start", None))
        p2 = _as_xy(getattr(item, "p2", None) or getattr(item, "end", None))
        point = _as_xy(getattr(item, "point", None) or getattr(item, "origin", None))
        direction = _as_xy(
            getattr(item, "direction", None) or getattr(item, "dir", None)
        )

    if p1 is not None and p2 is not None:
        unit = _unit_direction(p2[0] - p1[0], p2[1] - p1[1])
        if unit is None:
            return None
        return p1, unit

    if point is not None and direction is not None:
        unit = _unit_direction(direction[0], direction[1])
        if unit is None:
            return None
        return point, unit

    return None


def _line_angle_deg(
    dir_a: tuple[float, float], dir_b: tuple[float, float]
) -> float:
    """Acute angle in degrees between two undirected lines, in ``[0, 90]``."""
    dot = abs(dir_a[0] * dir_b[0] + dir_a[1] * dir_b[1])
    dot = min(1.0, max(0.0, dot))
    return math.degrees(math.acos(dot))


def _best_pair_angle_deg(
    directions: Sequence[tuple[float, float]],
) -> float:
    best = 0.0
    for i in range(len(directions)):
        for j in range(i + 1, len(directions)):
            best = max(best, _line_angle_deg(directions[i], directions[j]))
    return best


def _point_line_distance(
    point: tuple[float, float],
    origin: tuple[float, float],
    direction: tuple[float, float],
) -> float:
    dx = point[0] - origin[0]
    dy = point[1] - origin[1]
    # |perp · (p - origin)| with unit direction.
    return abs(dx * direction[1] - dy * direction[0])


def intersect_lines(lines: Iterable[Any]) -> FusionResult:
    """Least-squares intersection of board-plane dart axes.

    Each line is either two board points or a point plus a direction. The
    result is refused when fewer than two lines are usable, when the best
    pair meets at under 20°, or when the RMS distance from the fitted point
    to the lines exceeds 8 mm.
    """
    parsed: list[tuple[tuple[float, float], tuple[float, float]]] = []
    for item in lines:
        line = _parse_line(item)
        if line is not None:
            parsed.append(line)

    if len(parsed) < 2:
        fallback = parsed[0][0] if parsed else None
        return FusionResult(
            ok=False,
            point=fallback,
            residual_mm=math.inf,
            used_count=len(parsed),
            angle_deg=0.0,
            reason="fewer than 2 usable lines",
        )

    directions = [direction for _origin, direction in parsed]
    angle_deg = _best_pair_angle_deg(directions)
    if angle_deg < MIN_LINE_ANGLE_DEG:
        # Still produce the least-squares point for display.
        point, residual = _least_squares_intersection(parsed)
        return FusionResult(
            ok=False,
            point=point,
            residual_mm=residual,
            used_count=len(parsed),
            angle_deg=angle_deg,
            reason="best line pair meets under 20 degrees",
        )

    point, residual = _least_squares_intersection(parsed)
    if residual > MAX_LINE_RESIDUAL_MM:
        return FusionResult(
            ok=False,
            point=point,
            residual_mm=residual,
            used_count=len(parsed),
            angle_deg=angle_deg,
            reason="line residual exceeds 8 mm",
        )

    return FusionResult(
        ok=True,
        point=point,
        residual_mm=residual,
        used_count=len(parsed),
        angle_deg=angle_deg,
        reason="ok",
    )


def _least_squares_intersection(
    parsed: Sequence[tuple[tuple[float, float], tuple[float, float]]],
) -> tuple[tuple[float, float], float]:
    """Point minimising the sum of squared distances to the given lines."""
    # Each line contributes n · x = n · origin, with n the unit normal.
    rows = []
    rhs = []
    for origin, direction in parsed:
        nx, ny = -direction[1], direction[0]
        rows.append((nx, ny))
        rhs.append(nx * origin[0] + ny * origin[1])
    matrix = np.asarray(rows, dtype=float)
    target = np.asarray(rhs, dtype=float)
    solution, *_ = np.linalg.lstsq(matrix, target, rcond=None)
    point = (float(solution[0]), float(solution[1]))
    distances = [
        _point_line_distance(point, origin, direction)
        for origin, direction in parsed
    ]
    residual = math.sqrt(sum(d * d for d in distances) / len(distances))
    return point, residual


def _parse_tip(item: Any) -> tuple[float, float] | None:
    return _as_xy(item)


def _distance(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _cluster_tips(
    tips: Sequence[tuple[float, float]], max_spread_mm: float
) -> list[list[int]]:
    """Single-linkage clusters: tips join when pairwise distance ≤ spread."""
    n = len(tips)
    parent = list(range(n))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i: int, j: int) -> None:
        ri, rj = find(i), find(j)
        if ri != rj:
            parent[rj] = ri

    for i in range(n):
        for j in range(i + 1, n):
            if _distance(tips[i], tips[j]) <= max_spread_mm:
                union(i, j)

    groups: dict[int, list[int]] = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    return list(groups.values())


def fuse_tips(
    tips: Iterable[Any], max_spread_mm: float = DEFAULT_TIP_SPREAD_MM
) -> FusionResult:
    """Fuse per-camera board tips by clustering.

    The largest cluster of tips that lie within ``max_spread_mm`` of each
    other is averaged. Auto-accept requires at least two agreeing cameras.
    A single-camera result is refused (``ok=False``) but the point is still
    returned for display.
    """
    parsed: list[tuple[float, float]] = []
    for item in tips:
        tip = _parse_tip(item)
        if tip is not None:
            parsed.append(tip)

    if not parsed:
        return FusionResult(
            ok=False,
            point=None,
            residual_mm=math.inf,
            used_count=0,
            angle_deg=0.0,
            reason="no usable tips",
        )

    if len(parsed) == 1:
        return FusionResult(
            ok=False,
            point=parsed[0],
            residual_mm=0.0,
            used_count=1,
            angle_deg=0.0,
            reason="single camera; need at least 2 agreeing cameras",
        )

    clusters = _cluster_tips(parsed, max_spread_mm)

    def cluster_stats(indices: list[int]) -> tuple[tuple[float, float], float]:
        xs = [parsed[i][0] for i in indices]
        ys = [parsed[i][1] for i in indices]
        mean = (sum(xs) / len(xs), sum(ys) / len(ys))
        residual = max(_distance(mean, parsed[i]) for i in indices)
        return mean, residual

    ranked = sorted(
        clusters,
        key=lambda idxs: (len(idxs), -cluster_stats(idxs)[1]),
        reverse=True,
    )
    best = ranked[0]
    mean, residual = cluster_stats(best)

    if len(best) < 2:
        return FusionResult(
            ok=False,
            point=mean,
            residual_mm=residual,
            used_count=len(best),
            angle_deg=0.0,
            reason="cameras disagree; need at least 2 agreeing cameras",
        )

    if residual > max_spread_mm:
        return FusionResult(
            ok=False,
            point=mean,
            residual_mm=residual,
            used_count=len(best),
            angle_deg=0.0,
            reason="cluster spread exceeds max_spread_mm",
        )

    return FusionResult(
        ok=True,
        point=mean,
        residual_mm=residual,
        used_count=len(best),
        angle_deg=0.0,
        reason="ok",
    )
