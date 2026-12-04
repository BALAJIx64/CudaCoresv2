"""Video perception pipeline and CLI for TrafficGrid AI."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Protocol

from backend.contracts.topology import JUNCTION_COORDINATES
from backend.perception.analytics import (
    AnalyticsParams,
    FrameTracks,
    TrackDetection,
    analyze_track_sequence,
)
from backend.perception.detector import DEFAULT_VEHICLE_CLASSES, VehicleTracker
from backend.perception.geometry import DirectionalLine, parse_directional_lines


class FrameTracker(Protocol):
    """Protocol for frame-level vehicle trackers (YOLO11n+ByteTrack or test doubles)."""

    device_warnings: list[str]

    def track_frame(self, frame: Any) -> list[TrackDetection]:
        ...


def _draw_annotations(
    frame: Any,
    detections: list[TrackDetection],
    lines: list[DirectionalLine],
    timestamp_s: float,
    junction_id: str,
    cv2_mod: Any,
) -> Any:
    annotated = frame.copy()
    for line in lines:
        color = (0, 200, 0) if line.direction == "incoming" else (0, 165, 255)
        if line.direction is None:
            color = (200, 200, 0)
        p1 = (int(round(line.p1[0])), int(round(line.p1[1])))
        p2 = (int(round(line.p2[0])), int(round(line.p2[1])))
        cv2_mod.line(annotated, p1, p2, color, 2)
        label = line.edge_id or line.line_id
        cv2_mod.putText(
            annotated,
            label,
            (p1[0], max(15, p1[1] - 6)),
            cv2_mod.FONT_HERSHEY_SIMPLEX,
            0.5,
            color,
            1,
            cv2_mod.LINE_AA,
        )

    for det in detections:
        x1, y1, x2, y2 = (int(round(v)) for v in det.bbox_xyxy)
        cv2_mod.rectangle(annotated, (x1, y1), (x2, y2), (255, 180, 0), 2)
        cv2_mod.putText(
            annotated,
            f"#{det.track_id} {det.class_name}",
            (x1, max(15, y1 - 5)),
            cv2_mod.FONT_HERSHEY_SIMPLEX,
            0.45,
            (255, 255, 255),
            1,
            cv2_mod.LINE_AA,
        )

    cv2_mod.putText(
        annotated,
        f"Junction {junction_id} | t={timestamp_s:.1f}s | tracks={len(detections)}",
        (12, 24),
        cv2_mod.FONT_HERSHEY_SIMPLEX,
        0.6,
        (255, 255, 255),
        2,
        cv2_mod.LINE_AA,
    )
    return annotated


def analyze_video(
    video_path: str,
    junction_id: str,
    config: dict[str, Any] | None = None,
    *,
    tracker: FrameTracker | None = None,
) -> dict[str, Any]:
    """Analyze a prerecorded traffic video and return a contract-validated PerceptionOutput dict."""
    if junction_id not in JUNCTION_COORDINATES:
        raise ValueError(
            f"Unknown junction_id {junction_id!r}; expected one of {sorted(JUNCTION_COORDINATES)}."
        )

    cfg = dict(config or {})
    AnalyticsParams.from_config(cfg)
    max_duration_s = cfg.get("max_duration_s")
    max_duration_val: float | None = None
    if max_duration_s is not None:
        max_duration_val = float(max_duration_s)
        if max_duration_val <= 0:
            raise ValueError("max_duration_s must be positive")

    source_path = Path(video_path)
    if not source_path.is_file():
        raise FileNotFoundError(f"Video file not found: {video_path}")

    try:
        import cv2  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "OpenCV (cv2) is required to read video files. "
            "Install dependencies from backend/perception/requirements.txt."
        ) from exc

    cap = cv2.VideoCapture(str(source_path))
    if not cap.isOpened():
        raise RuntimeError(f"Failed to open video file: {video_path}")

    extra_warnings: list[str] = []
    writer = None
    annotated_out: str | None = cfg.get("annotated_video_path")

    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        if fps <= 0:
            fps = float(cfg.get("fallback_fps", 30.0))
            extra_warnings.append(
                f"Video FPS metadata missing; assumed {fps:.1f} FPS for timestamps."
            )

        frame_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        frame_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

        frame_stride = max(1, int(cfg.get("frame_stride", 1)))

        active_tracker = tracker
        if active_tracker is None:
            raw_classes = cfg.get("vehicle_classes", DEFAULT_VEHICLE_CLASSES)
            active_tracker = VehicleTracker(
                weights_path=cfg.get("weights_path"),
                device=str(cfg.get("device", "auto")),
                confidence_threshold=float(cfg.get("confidence_threshold", 0.25)),
                vehicle_classes=tuple(int(c) for c in raw_classes),
            )
        extra_warnings.extend(getattr(active_tracker, "device_warnings", []))

        lines: list[DirectionalLine] = []
        writer_initialized = False

        frames_data: list[FrameTracks] = []
        frame_idx = 0
        last_timestamp_s = 0.0

        stopped_by_max_duration = False
        while True:
            ok, frame = cap.read()
            if not ok or frame is None or getattr(frame, "size", 0) == 0:
                break

            timestamp_s = frame_idx / fps
            if max_duration_val is not None and timestamp_s > max_duration_val:
                stopped_by_max_duration = True
                break

            if frame_idx % frame_stride == 0:
                actual_h, actual_w = frame.shape[:2]
                if not lines and (frame_width <= 0 or frame_height <= 0 or (actual_w, actual_h) != (frame_width, frame_height)):
                    frame_width, frame_height = actual_w, actual_h
                elif frame_width <= 0 or frame_height <= 0:
                    frame_width, frame_height = actual_w, actual_h

                if not writer_initialized:
                    lines, _ = parse_directional_lines(
                        config=cfg,
                        junction_id=junction_id,
                        frame_width=actual_w,
                        frame_height=actual_h,
                    )
                    if annotated_out:
                        out_path = Path(annotated_out)
                        out_path.parent.mkdir(parents=True, exist_ok=True)
                        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                        out_fps = max(1.0, fps / frame_stride)
                        writer = cv2.VideoWriter(
                            str(out_path),
                            fourcc,
                            out_fps,
                            (actual_w, actual_h),
                        )
                        if not writer.isOpened():
                            extra_warnings.append(
                                f"Could not open VideoWriter for {annotated_out}; skipping annotated video."
                            )
                            writer = None
                            annotated_out = None
                        else:
                            annotated_out = str(out_path)
                    writer_initialized = True

                detections = active_tracker.track_frame(frame)
                frames_data.append(FrameTracks(timestamp_s=timestamp_s, detections=detections))
                last_timestamp_s = timestamp_s
                if writer is not None:
                    annotated_frame = _draw_annotations(
                        frame, detections, lines, timestamp_s, junction_id, cv2
                    )
                    writer.write(annotated_frame)

            frame_idx += 1

        if annotated_out and not writer_initialized:
            extra_warnings.append(
                f"Skipped annotated video {annotated_out} because 0 frames were decoded."
            )
            annotated_out = None

        metadata_duration_s = (total_frames / fps) if total_frames > 0 else 0.0
        if total_frames > 0 and not stopped_by_max_duration:
            if frame_idx == 0:
                extra_warnings.append(
                    f"Video reported {total_frames} frames ({metadata_duration_s:.2f}s) "
                    "but 0 frames could be decoded."
                )
            elif frame_idx < total_frames:
                extra_warnings.append(
                    f"Video decoding stopped early at frame {frame_idx} of {total_frames}; "
                    "remaining frames could not be read."
                )
        duration_s = max(metadata_duration_s, last_timestamp_s)
        if max_duration_val is not None:
            duration_s = min(duration_s, max_duration_val)

        return analyze_track_sequence(
            frames_data,
            junction_id=junction_id,
            duration_s=duration_s,
            frame_width=max(frame_width, 1),
            frame_height=max(frame_height, 1),
            config=cfg,
            annotated_video_path=annotated_out,
            extra_warnings=extra_warnings,
        )
    finally:
        cap.release()
        if writer is not None:
            writer.release()


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Analyze a prerecorded traffic video for a TrafficGrid AI junction."
    )
    parser.add_argument("--video", required=True, help="Path to local input video file.")
    parser.add_argument(
        "--junction",
        required=True,
        choices=sorted(JUNCTION_COORDINATES),
        help="Observed junction ID (A, B, C, or D).",
    )
    parser.add_argument("--output", required=True, help="Path to write output perception JSON.")
    parser.add_argument("--config", help="Optional JSON file with perception config and lines.")
    parser.add_argument("--annotated-video", help="Optional local path for annotated MP4 output.")
    parser.add_argument("--weights", help="Optional YOLO11n weights path (default: yolo11n.pt).")
    parser.add_argument("--device", default=None, help="Inference device: auto, cpu, or cuda (default: auto).")
    parser.add_argument("--window-s", type=float, default=None, help="Observation window seconds (default: 60.0).")
    parser.add_argument("--frame-stride", type=int, default=None, help="Process every Nth frame (default: 1).")
    parser.add_argument("--max-duration-s", type=float, help="Optional clip duration cap in seconds.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    config: dict[str, Any] = {}
    if args.config:
        config = json.loads(Path(args.config).read_text(encoding="utf-8"))

    if args.window_s is not None:
        config["window_s"] = args.window_s
    else:
        config.setdefault("window_s", 60.0)

    if args.frame_stride is not None:
        config["frame_stride"] = args.frame_stride
    else:
        config.setdefault("frame_stride", 1)

    if args.device is not None:
        config["device"] = args.device
    else:
        config.setdefault("device", "auto")
    if args.weights:
        config["weights_path"] = args.weights
    if args.annotated_video:
        config["annotated_video_path"] = args.annotated_video
    if args.max_duration_s is not None:
        config["max_duration_s"] = args.max_duration_s

    result = analyze_video(args.video, args.junction, config)
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
