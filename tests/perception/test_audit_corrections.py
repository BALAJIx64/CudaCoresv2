"""Regression tests for Milestone 1 audit bug fixes and geometry corrections."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import cv2
import numpy as np

from backend.contracts import PerceptionOutput
from backend.perception.analytics import FrameTracks, TrackDetection, analyze_track_sequence
from backend.perception.geometry import CrossingTracker, DirectionalLine, parse_directional_lines
from backend.perception.pipeline import analyze_video, main


class _StubTracker:
    device_warnings: list[str] = []

    def track_frame(self, frame) -> list[TrackDetection]:
        return []


class _FailingTracker:
    device_warnings: list[str] = []

    def track_frame(self, frame) -> list[TrackDetection]:
        raise RuntimeError("simulated inference error")


class _BadMetadataCapture:
    """Mock VideoCapture returning 0x0 metadata dimensions for 320x240 frames."""

    def __init__(self, *, readable_frames: int = 3) -> None:
        self._readable_frames = readable_frames
        self._idx = 0

    def isOpened(self) -> bool:
        return True

    def get(self, prop_id: int) -> float:
        if prop_id == cv2.CAP_PROP_FPS:
            return 10.0
        if prop_id == cv2.CAP_PROP_FRAME_COUNT:
            return float(self._readable_frames)
        if prop_id in (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT):
            return 0.0
        return 0.0

    def read(self):
        if self._idx >= self._readable_frames:
            return False, None
        self._idx += 1
        return True, np.zeros((240, 320, 3), dtype=np.uint8)

    def release(self) -> None:
        return None


class AuditCorrectionTests(unittest.TestCase):
    def test_cli_explicit_flags_override_config_and_omitted_flags_preserve_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            cfg_path = tmp_dir / "cfg.json"
            out_path = tmp_dir / "out.json"
            cfg_path.write_text(
                json.dumps({"window_s": 15.0, "frame_stride": 2, "device": "cuda"}),
                encoding="utf-8",
            )

            captured: dict = {}

            def _fake_analyze(video_path, junction_id, config):
                captured["override"] = dict(config)
                return {
                    "junction_id": junction_id,
                    "source": "recorded_video",
                    "duration_s": 0.0,
                    "observations": [],
                    "annotated_video_path": None,
                    "warnings": [],
                }

            with patch("backend.perception.pipeline.analyze_video", side_effect=_fake_analyze):
                main(
                    [
                        "--video",
                        "v.mp4",
                        "--junction",
                        "B",
                        "--output",
                        str(out_path),
                        "--config",
                        str(cfg_path),
                        "--window-s",
                        "10",
                        "--frame-stride",
                        "3",
                        "--device",
                        "cpu",
                    ]
                )
            self.assertEqual(captured["override"]["window_s"], 10.0)
            self.assertEqual(captured["override"]["frame_stride"], 3)
            self.assertEqual(captured["override"]["device"], "cpu")

            def _fake_analyze_keep(video_path, junction_id, config):
                captured["preserve"] = dict(config)
                return {
                    "junction_id": junction_id,
                    "source": "recorded_video",
                    "duration_s": 0.0,
                    "observations": [],
                    "annotated_video_path": None,
                    "warnings": [],
                }

            with patch("backend.perception.pipeline.analyze_video", side_effect=_fake_analyze_keep):
                main(
                    [
                        "--video",
                        "v.mp4",
                        "--junction",
                        "B",
                        "--output",
                        str(out_path),
                        "--config",
                        str(cfg_path),
                    ]
                )
            self.assertEqual(captured["preserve"]["window_s"], 15.0)
            self.assertEqual(captured["preserve"]["frame_stride"], 2)
            self.assertEqual(captured["preserve"]["device"], "cuda")

    def test_lazy_videowriter_uses_actual_frame_dimensions_and_releases_on_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            video_path = tmp_dir / "bad_meta.mp4"
            video_path.write_bytes(b"placeholder")
            ann_path = tmp_dir / "ann.mp4"

            mock_writer = MagicMock()
            mock_writer.isOpened.return_value = True

            with (
                patch("cv2.VideoCapture", return_value=_BadMetadataCapture(readable_frames=2)),
                patch("cv2.VideoWriter", return_value=mock_writer) as writer_cls,
            ):
                res = analyze_video(
                    str(video_path),
                    "B",
                    {"annotated_video_path": str(ann_path)},
                    tracker=_StubTracker(),
                )

            PerceptionOutput.model_validate(res)
            self.assertEqual(writer_cls.call_args[0][3], (320, 240))
            self.assertEqual(mock_writer.write.call_count, 2)
            mock_writer.release.assert_called_once()

            mock_writer_err = MagicMock()
            mock_writer_err.isOpened.return_value = True
            with (
                patch("cv2.VideoCapture", return_value=_BadMetadataCapture(readable_frames=2)),
                patch("cv2.VideoWriter", return_value=mock_writer_err),
            ):
                with self.assertRaises(RuntimeError):
                    analyze_video(
                        str(video_path),
                        "B",
                        {"annotated_video_path": str(ann_path)},
                        tracker=_FailingTracker(),
                    )
            mock_writer_err.release.assert_called_once()

    def test_configuration_validation_rejects_invalid_bounds(self):
        invalid_configs = [
            {"window_s": 0},
            {"stationary_min_duration_s": 0},
            {"stationary_min_duration_s": -1.0},
            {"stationary_displacement_px": -0.5},
            {"incident_min_stationary_vehicles": 0},
            {"incident_min_stationary_ratio": -0.1},
            {"incident_min_stationary_ratio": 1.1},
            {"incident_min_duration_s": -1.0},
        ]
        for cfg in invalid_configs:
            with self.subTest(cfg=cfg), self.assertRaises(ValueError):
                analyze_track_sequence(
                    [],
                    junction_id="B",
                    duration_s=10.0,
                    frame_width=320,
                    frame_height=240,
                    config=cfg,
                )

        with tempfile.TemporaryDirectory() as tmp:
            video_path = Path(tmp) / "v.mp4"
            video_path.write_bytes(b"placeholder")
            with self.assertRaises(ValueError):
                analyze_video(str(video_path), "B", {"max_duration_s": 0}, tracker=_StubTracker())
            with self.assertRaises(ValueError):
                analyze_video(str(video_path), "B", {"max_duration_s": -2.0}, tracker=_StubTracker())

    def test_track_starting_on_line_is_not_counted_while_true_crossing_is(self):
        line = DirectionalLine(
            line_id="mid",
            p1=(100.0, 0.0),
            p2=(100.0, 200.0),
            direction="incoming",
            edge_id="A_B",
        )
        tracker = CrossingTracker([line])

        # Track 1 originates directly on x=100, then moves to x=120 -> NOT a crossing
        self.assertEqual(tracker.update(1, (100.0, 100.0), 1.0), [])
        self.assertEqual(tracker.update(1, (120.0, 100.0), 2.0), [])

        # Track 2 starts at x=80, lands on x=100, then moves to x=120 -> counted once at t=3
        self.assertEqual(tracker.update(2, (80.0, 100.0), 1.0), [])
        self.assertEqual(tracker.update(2, (100.0, 100.0), 2.0), [])
        events = tracker.update(2, (120.0, 100.0), 3.0)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].track_id, 2)

    def test_zero_length_counting_line_is_ignored_with_warning(self):
        lines, warnings = parse_directional_lines(
            {
                "directional_lines": [
                    {
                        "line_id": "degenerate",
                        "p1": [100, 100],
                        "p2": [100, 100],
                        "direction": "incoming",
                        "edge_id": "A_B",
                    }
                ]
            },
            junction_id="B",
            frame_width=400,
            frame_height=200,
        )
        self.assertEqual(lines, [])
        self.assertTrue(any("zero-length" in w.lower() for w in warnings))

    def test_multiple_lines_same_edge_deduplicate_per_track_and_preserve_distinct_tracks(self):
        # Two incoming lanes mapped to A_B, plus one outgoing line mapped to B_B_N
        config = {
            "window_s": 30.0,
            "directional_lines": [
                {
                    "line_id": "lane1",
                    "p1": [100, 0],
                    "p2": [100, 200],
                    "direction": "incoming",
                    "edge_id": "A_B",
                },
                {
                    "line_id": "lane2",
                    "p1": [150, 0],
                    "p2": [150, 200],
                    "direction": "incoming",
                    "edge_id": "A_B",
                },
                {
                    "line_id": "exit_n",
                    "p1": [250, 0],
                    "p2": [250, 200],
                    "direction": "outgoing",
                    "edge_id": "B_B_N",
                },
            ],
        }
        frames = [
            # Track 1 crosses lane1, lane2 (same edge A_B), AND exit_n (B_B_N)
            FrameTracks(
                1.0,
                [
                    TrackDetection(1, (80.0, 100.0), (70, 90, 90, 110)),
                    TrackDetection(2, (130.0, 150.0), (120, 140, 140, 160)),
                ],
            ),
            FrameTracks(
                2.0,
                [
                    TrackDetection(1, (120.0, 100.0), (110, 90, 130, 110)),
                    TrackDetection(2, (170.0, 150.0), (160, 140, 180, 160)),
                ],
            ),
            FrameTracks(
                3.0,
                [
                    TrackDetection(1, (170.0, 100.0), (160, 90, 180, 110)),
                    TrackDetection(2, (170.0, 150.0), (160, 140, 180, 160)),
                ],
            ),
            FrameTracks(
                4.0,
                [
                    TrackDetection(1, (270.0, 100.0), (260, 90, 280, 110)),
                    TrackDetection(2, (170.0, 150.0), (160, 140, 180, 160)),
                ],
            ),
        ]
        res = analyze_track_sequence(
            frames,
            junction_id="B",
            duration_s=30.0,
            frame_width=400,
            frame_height=200,
            config=config,
        )
        validated = PerceptionOutput.model_validate(res)
        obs = validated.observations[0]
        # Only 2 unique tracks (track 1 and track 2) crossed A_B in 30s -> 4.0 veh/min (not 6.0)
        self.assertEqual(obs.incoming_vehicles_per_min, 4.0)
        # 1 track (track 1) crossed outgoing B_B_N in 30s -> 2.0 veh/min
        self.assertEqual(obs.outgoing_vehicles_per_min, 2.0)
        self.assertEqual(
            [(f.edge_id, f.vehicles_per_min) for f in obs.directional_flows],
            [("A_B", 4.0), ("B_B_N", 2.0)],
        )


if __name__ == "__main__":
    unittest.main()
