"""Windowed traffic flow, stationary duration, and incident heuristic analytics."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Iterable

from backend.contracts import PerceptionOutput
from backend.perception.geometry import (
    CrossingEvent,
    CrossingTracker,
    DirectionalLine,
    Point,
    parse_directional_lines,
)


@dataclass(frozen=True, slots=True)
class TrackDetection:
    """Single tracked vehicle detection in a frame."""

    track_id: int
    centroid: Point
    bbox_xyxy: tuple[float, float, float, float]
    class_name: str = "vehicle"
    confidence: float = 1.0


@dataclass(frozen=True, slots=True)
class FrameTracks:
    """All tracked vehicle detections for one video frame."""

    timestamp_s: float
    detections: list[TrackDetection]


@dataclass(frozen=True, slots=True)
class AnalyticsParams:
    """Configuration parameters for windowed flow and stationary incident heuristics."""

    window_s: float = 60.0
    stationary_displacement_px: float = 12.0
    stationary_min_duration_s: float = 5.0
    incident_min_stationary_vehicles: int = 3
    incident_min_stationary_ratio: float = 0.5
    incident_min_duration_s: float = 30.0

    @classmethod
    def from_config(cls, config: dict[str, Any] | None) -> "AnalyticsParams":
        defaults = cls()
        if not config:
            return defaults
        window_s = float(config.get("window_s", defaults.window_s))
        if window_s <= 0:
            raise ValueError("window_s must be positive")

        stationary_displacement_px = float(
            config.get("stationary_displacement_px", defaults.stationary_displacement_px)
        )
        if stationary_displacement_px < 0:
            raise ValueError("stationary_displacement_px must be nonnegative")

        stationary_min_duration_s = float(
            config.get("stationary_min_duration_s", defaults.stationary_min_duration_s)
        )
        if stationary_min_duration_s <= 0:
            raise ValueError("stationary_min_duration_s must be positive")

        incident_min_stationary_vehicles = int(
            config.get(
                "incident_min_stationary_vehicles",
                defaults.incident_min_stationary_vehicles,
            )
        )
        if incident_min_stationary_vehicles < 1:
            raise ValueError("incident_min_stationary_vehicles must be at least 1")

        incident_min_stationary_ratio = float(
            config.get("incident_min_stationary_ratio", defaults.incident_min_stationary_ratio)
        )
        if not 0.0 <= incident_min_stationary_ratio <= 1.0:
            raise ValueError("incident_min_stationary_ratio must be between 0 and 1")

        incident_min_duration_s = float(
            config.get("incident_min_duration_s", defaults.incident_min_duration_s)
        )
        if incident_min_duration_s < 0:
            raise ValueError("incident_min_duration_s must be nonnegative")

        return cls(
            window_s=window_s,
            stationary_displacement_px=stationary_displacement_px,
            stationary_min_duration_s=stationary_min_duration_s,
            incident_min_stationary_vehicles=incident_min_stationary_vehicles,
            incident_min_stationary_ratio=incident_min_stationary_ratio,
            incident_min_duration_s=incident_min_duration_s,
        )


class StationaryTracker:
    """Tracks continuous stationary duration per track_id based on centroid displacement."""

    def __init__(self, max_displacement_px: float) -> None:
        self._max_displacement_px = max_displacement_px
        self._anchor_point: dict[int, Point] = {}
        self._anchor_time: dict[int, float] = {}

    def update(self, track_id: int, centroid: Point, timestamp_s: float) -> float:
        """Update track position and return continuous stationary duration in seconds."""
        anchor = self._anchor_point.get(track_id)
        if anchor is None:
            self._anchor_point[track_id] = centroid
            self._anchor_time[track_id] = timestamp_s
            return 0.0

        dist = math.hypot(centroid[0] - anchor[0], centroid[1] - anchor[1])
        if dist <= self._max_displacement_px:
            return max(0.0, timestamp_s - self._anchor_time[track_id])

        self._anchor_point[track_id] = centroid
        self._anchor_time[track_id] = timestamp_s
        return 0.0


def _build_window_observation(
    *,
    window_start_s: float,
    window_end_s: float,
    has_frames: bool,
    active_track_ids: set[int],
    stationary_durations: dict[int, float],
    crossings: list[CrossingEvent],
    has_incoming_line: bool,
    has_outgoing_line: bool,
    mapped_edge_ids: list[str],
    params: AnalyticsParams,
) -> tuple[dict[str, Any], bool]:
    effective_window_s = max(window_end_s - window_start_s, 1e-6)
    if not has_frames:
        directional_flows = [
            {"edge_id": edge_id, "vehicles_per_min": None}
            for edge_id in mapped_edge_ids
        ]
        observation = {
            "timestamp_s": round(window_end_s, 3),
            "window_s": round(effective_window_s, 3),
            "vehicle_count": None,
            "stationary_vehicles": None,
            "incoming_vehicles_per_min": None,
            "outgoing_vehicles_per_min": None,
            "directional_flows": directional_flows,
            "incident_suspected": False,
            "incident_reason": None,
        }
        return observation, False

    vehicle_count = len(active_track_ids)

    stationary_tracks = [
        stationary_durations.get(tid, 0.0)
        for tid in active_track_ids
        if stationary_durations.get(tid, 0.0) >= params.stationary_min_duration_s
    ]
    stationary_vehicles = len(stationary_tracks)
    max_stationary_s = max(stationary_tracks, default=0.0)

    # Deduplicate multi-lane crossings mapped to the same directional edge_id per track
    seen_incoming: set[tuple[int, str]] = set()
    seen_outgoing: set[tuple[int, str]] = set()
    incoming_crossings = 0
    outgoing_crossings = 0
    for c in crossings:
        flow_key = (c.track_id, c.edge_id if c.edge_id is not None else c.line_id)
        if c.direction == "incoming" and flow_key not in seen_incoming:
            seen_incoming.add(flow_key)
            incoming_crossings += 1
        elif c.direction == "outgoing" and flow_key not in seen_outgoing:
            seen_outgoing.add(flow_key)
            outgoing_crossings += 1

    incoming_rate = (
        round((incoming_crossings / effective_window_s) * 60.0, 2)
        if has_incoming_line
        else None
    )
    outgoing_rate = (
        round((outgoing_crossings / effective_window_s) * 60.0, 2)
        if has_outgoing_line
        else None
    )

    edge_tracks: dict[str, set[int]] = {edge_id: set() for edge_id in mapped_edge_ids}
    for event in crossings:
        if event.edge_id is not None and event.edge_id in edge_tracks:
            edge_tracks[event.edge_id].add(event.track_id)

    directional_flows = [
        {
            "edge_id": edge_id,
            "vehicles_per_min": round((len(edge_tracks[edge_id]) / effective_window_s) * 60.0, 2),
        }
        for edge_id in mapped_edge_ids
    ]

    stationary_ratio = (stationary_vehicles / vehicle_count) if vehicle_count > 0 else 0.0
    incident_suspected = (
        stationary_vehicles >= params.incident_min_stationary_vehicles
        and (
            stationary_ratio >= params.incident_min_stationary_ratio
            or max_stationary_s >= params.incident_min_duration_s
        )
    )
    incident_reason: str | None = None
    if incident_suspected:
        incident_reason = (
            f"persistent stationary tracks: {stationary_vehicles}/{vehicle_count} vehicles "
            f"stationary >= {params.stationary_min_duration_s:.1f}s "
            f"(max {max_stationary_s:.1f}s; unconfirmed heuristic)"
        )

    observation = {
        "timestamp_s": round(window_end_s, 3),
        "window_s": round(effective_window_s, 3),
        "vehicle_count": vehicle_count,
        "stationary_vehicles": stationary_vehicles,
        "incoming_vehicles_per_min": incoming_rate,
        "outgoing_vehicles_per_min": outgoing_rate,
        "directional_flows": directional_flows,
        "incident_suspected": incident_suspected,
        "incident_reason": incident_reason,
    }
    return observation, incident_suspected


def analyze_track_sequence(
    frames: Iterable[FrameTracks],
    *,
    junction_id: str,
    duration_s: float,
    frame_width: int,
    frame_height: int,
    config: dict[str, Any] | None = None,
    annotated_video_path: str | None = None,
    extra_warnings: list[str] | None = None,
) -> dict[str, Any]:
    """Aggregate tracked detections into a validated PerceptionOutput dictionary."""
    params = AnalyticsParams.from_config(config)
    lines, line_warnings = parse_directional_lines(
        config=config,
        junction_id=junction_id,
        frame_width=frame_width,
        frame_height=frame_height,
    )
    warnings: list[str] = list(extra_warnings or []) + line_warnings

    if duration_s <= 0:
        warnings.append("Video duration is zero; no observations generated.")
        payload = {
            "junction_id": junction_id,
            "source": "recorded_video",
            "duration_s": 0.0,
            "observations": [],
            "annotated_video_path": annotated_video_path,
            "warnings": warnings,
        }
        return PerceptionOutput.model_validate(payload).model_dump(mode="json")

    has_incoming_line = any(line.direction == "incoming" for line in lines)
    has_outgoing_line = any(line.direction == "outgoing" for line in lines)
    mapped_edge_ids = sorted({line.edge_id for line in lines if line.edge_id is not None})

    crossing_tracker = CrossingTracker(lines)
    stationary_tracker = StationaryTracker(params.stationary_displacement_px)

    observations: list[dict[str, Any]] = []
    window_start_s = 0.0
    next_window_end_s = min(params.window_s, duration_s)
    window_crossings: list[CrossingEvent] = []
    latest_active_ids: set[int] = set()
    latest_stationary_durations: dict[int, float] = {}
    window_has_frames = False
    any_frames = False
    empty_window_count = 0
    any_incident_suspected = False

    def flush_window(end_s: float) -> None:
        nonlocal window_start_s, next_window_end_s, window_crossings, latest_active_ids, latest_stationary_durations, window_has_frames, empty_window_count, any_incident_suspected
        obs, suspected = _build_window_observation(
            window_start_s=window_start_s,
            window_end_s=end_s,
            has_frames=window_has_frames,
            active_track_ids=latest_active_ids,
            stationary_durations=latest_stationary_durations,
            crossings=window_crossings,
            has_incoming_line=has_incoming_line,
            has_outgoing_line=has_outgoing_line,
            mapped_edge_ids=mapped_edge_ids,
            params=params,
        )
        observations.append(obs)
        if not window_has_frames:
            empty_window_count += 1
        if suspected:
            any_incident_suspected = True
        window_crossings = []
        latest_active_ids = set()
        latest_stationary_durations = {}
        window_has_frames = False
        window_start_s = end_s
        next_window_end_s = min(window_start_s + params.window_s, duration_s)

    for frame in frames:
        any_frames = True
        ts = min(max(0.0, float(frame.timestamp_s)), duration_s)
        while ts > next_window_end_s + 1e-6 and window_start_s < duration_s:
            flush_window(next_window_end_s)

        window_has_frames = True
        current_ids: set[int] = set()
        current_durations: dict[int, float] = {}
        for det in frame.detections:
            current_ids.add(det.track_id)
            current_durations[det.track_id] = stationary_tracker.update(
                det.track_id, det.centroid, ts
            )
            window_crossings.extend(
                crossing_tracker.update(det.track_id, det.centroid, ts)
            )
        latest_active_ids = current_ids
        latest_stationary_durations = current_durations

    while window_start_s < duration_s - 1e-6 or not observations:
        flush_window(next_window_end_s)

    if not any_frames:
        warnings.append(
            "No video frames were processed; unavailable measurements are reported as null."
        )
    elif empty_window_count > 0:
        warnings.append(
            f"{empty_window_count} observation window(s) contained no processed frames; "
            "unavailable measurements in those windows are reported as null."
        )

    if any_incident_suspected:
        warnings.append(
            "Suspected incident is based on persistent stationary tracks only; "
            "red-light queues cannot be distinguished from obstructions without signal phase context."
        )

    payload = {
        "junction_id": junction_id,
        "source": "recorded_video",
        "duration_s": round(duration_s, 3),
        "observations": observations,
        "annotated_video_path": annotated_video_path,
        "warnings": warnings,
    }
    return PerceptionOutput.model_validate(payload).model_dump(mode="json")
