"""2D line-crossing geometry and per-track deduplication for TrafficGrid AI perception."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Literal

from backend.contracts.topology import EDGE_ENDPOINTS

Point = tuple[float, float]
DirectionKind = Literal["incoming", "outgoing"]

_EPS = 1e-6


@dataclass(frozen=True, slots=True)
class DirectionalLine:
    """A counting line placed across an approach or exit in image coordinates."""

    line_id: str
    p1: Point
    p2: Point
    direction: DirectionKind | None = None
    edge_id: str | None = None
    expected_side_sign: int | None = None


@dataclass(frozen=True, slots=True)
class CrossingEvent:
    """A deduplicated line-crossing event emitted for a tracked vehicle."""

    timestamp_s: float
    track_id: int
    line_id: str
    direction: DirectionKind | None
    edge_id: str | None


def signed_side(point: Point, line_p1: Point, line_p2: Point) -> int:
    """Return -1, 0, or +1 indicating which side of directed segment p1->p2 point lies on."""
    dx = line_p2[0] - line_p1[0]
    dy = line_p2[1] - line_p1[1]
    cross = dx * (point[1] - line_p1[1]) - dy * (point[0] - line_p1[0])
    if cross > _EPS:
        return 1
    if cross < -_EPS:
        return -1
    return 0


def _on_segment(p: Point, a: Point, b: Point) -> bool:
    return (
        min(a[0], b[0]) - _EPS <= p[0] <= max(a[0], b[0]) + _EPS
        and min(a[1], b[1]) - _EPS <= p[1] <= max(a[1], b[1]) + _EPS
    )


def segments_intersect(a1: Point, a2: Point, b1: Point, b2: Point) -> bool:
    """Return True if closed 2D segments a1-a2 and b1-b2 intersect."""
    o1 = signed_side(b1, a1, a2)
    o2 = signed_side(b2, a1, a2)
    o3 = signed_side(a1, b1, b2)
    o4 = signed_side(a2, b1, b2)

    if o1 != o2 and o3 != o4:
        return True
    if o1 == 0 and _on_segment(b1, a1, a2):
        return True
    if o2 == 0 and _on_segment(b2, a1, a2):
        return True
    if o3 == 0 and _on_segment(a1, b1, b2):
        return True
    if o4 == 0 and _on_segment(a2, b1, b2):
        return True
    return False


def parse_directional_lines(
    config: dict[str, Any] | None,
    junction_id: str,
    frame_width: int,
    frame_height: int,
) -> tuple[list[DirectionalLine], list[str]]:
    """Parse directional line definitions from config and validate against shared topology.

    Unmapped or invalid edge IDs are dropped from directional edge mapping with an explicit
    warning rather than fabricating connectivity.
    """
    warnings: list[str] = []
    if not config:
        warnings.append(
            "No directional_lines configured; incoming/outgoing/directional flow rates are null."
        )
        return [], warnings

    raw_lines = config.get("directional_lines")
    if raw_lines is None:
        raw_lines = config.get("lines")
    if not raw_lines:
        warnings.append(
            "No directional_lines configured; incoming/outgoing/directional flow rates are null."
        )
        return [], warnings

    lines: list[DirectionalLine] = []
    for idx, item in enumerate(raw_lines):
        if not isinstance(item, dict):
            warnings.append(f"Ignored malformed directional_lines[{idx}] entry (expected object).")
            continue

        line_id = str(item.get("line_id") or item.get("name") or f"line_{idx}")
        raw_p1 = item.get("p1")
        raw_p2 = item.get("p2")
        if (
            not isinstance(raw_p1, (list, tuple))
            or not isinstance(raw_p2, (list, tuple))
            or len(raw_p1) != 2
            or len(raw_p2) != 2
        ):
            warnings.append(f"Ignored directional line {line_id!r}: invalid p1/p2 coordinates.")
            continue

        p1 = (float(raw_p1[0]), float(raw_p1[1]))
        p2 = (float(raw_p2[0]), float(raw_p2[1]))
        if item.get("normalized", False):
            p1 = (p1[0] * frame_width, p1[1] * frame_height)
            p2 = (p2[0] * frame_width, p2[1] * frame_height)

        if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) <= _EPS:
            warnings.append(
                f"Ignored directional line {line_id!r}: p1 and p2 are identical (zero-length line)."
            )
            continue

        raw_direction = item.get("direction")
        direction: DirectionKind | None = None
        if raw_direction in ("incoming", "outgoing"):
            direction = raw_direction
        elif raw_direction is not None:
            warnings.append(
                f"Directional line {line_id!r} has unknown direction {raw_direction!r}; "
                "excluded from incoming/outgoing totals."
            )

        raw_edge_id = item.get("edge_id")
        edge_id: str | None = None
        if raw_edge_id is not None:
            candidate = str(raw_edge_id)
            if candidate not in EDGE_ENDPOINTS:
                warnings.append(
                    f"Directional line {line_id!r} references unknown edge_id {candidate!r}; "
                    "omitted from directional_flows."
                )
            elif junction_id not in EDGE_ENDPOINTS[candidate]:
                warnings.append(
                    f"Directional line {line_id!r} edge_id {candidate!r} does not meet "
                    f"junction {junction_id!r}; omitted from directional_flows."
                )
            else:
                edge_id = candidate

        raw_side = item.get("expected_side_sign")
        expected_side_sign: int | None = None
        if raw_side in (-1, 1):
            expected_side_sign = int(raw_side)
        elif raw_side is not None:
            warnings.append(
                f"Directional line {line_id!r} has invalid expected_side_sign {raw_side!r}; "
                "accepting crossings from either side."
            )

        lines.append(
            DirectionalLine(
                line_id=line_id,
                p1=p1,
                p2=p2,
                direction=direction,
                edge_id=edge_id,
                expected_side_sign=expected_side_sign,
            )
        )

    if not lines:
        warnings.append(
            "No valid directional lines remained after validation; flow rates are null."
        )
    return lines, warnings


class CrossingTracker:
    """Tracks per-vehicle centroids and deduplicates line crossings per (track_id, line_id)."""

    def __init__(self, lines: list[DirectionalLine]) -> None:
        self._lines = lines
        self._last_point: dict[int, Point] = {}
        self._last_nonzero_side: dict[tuple[int, str], int] = {}
        self._counted: set[tuple[int, str]] = set()

    def update(self, track_id: int, centroid: Point, timestamp_s: float) -> list[CrossingEvent]:
        """Update track position and return any new deduplicated crossing events."""
        prev = self._last_point.get(track_id)
        self._last_point[track_id] = centroid
        if not self._lines:
            return []

        if prev is None:
            for line in self._lines:
                side = signed_side(centroid, line.p1, line.p2)
                if side != 0:
                    self._last_nonzero_side[(track_id, line.line_id)] = side
            return []

        events: list[CrossingEvent] = []
        for line in self._lines:
            key = (track_id, line.line_id)
            curr_side = signed_side(centroid, line.p1, line.p2)
            prev_nz = self._last_nonzero_side.get(key)

            if key not in self._counted and segments_intersect(prev, centroid, line.p1, line.p2):
                # Require a prior non-zero side opposite to curr_side so tracks originating
                # directly on the line or stepping onto and back off it do not count.
                if (
                    prev_nz is not None
                    and curr_side != 0
                    and curr_side != prev_nz
                    and (line.expected_side_sign is None or curr_side == line.expected_side_sign)
                ):
                    self._counted.add(key)
                    events.append(
                        CrossingEvent(
                            timestamp_s=timestamp_s,
                            track_id=track_id,
                            line_id=line.line_id,
                            direction=line.direction,
                            edge_id=line.edge_id,
                        )
                    )

            if curr_side != 0:
                self._last_nonzero_side[key] = curr_side
        return events
