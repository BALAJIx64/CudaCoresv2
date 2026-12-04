"""Regression tests for unavailable (null) vs measured-zero perception semantics."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from backend.contracts import PerceptionOutput
from backend.perception.analytics import FrameTracks, TrackDetection, analyze_track_sequence
from backend.perception.pipeline import analyze_video


class _FakeCapture:
    """Mock cv2.VideoCapture for testing zero-frame and partially unreadable videos."""

    def __init__(self, *, fps: float, total_frames: int, readable_frames: int) -> None:
        self._fps = fps
        self._total_frames = total_frames
        self._readable_frames = readable_frames
        self._idx = 0
        self._width = 320
        self._height = 240

    def isOpened(self) -> bool:
        return True

    def get(self, prop_id: int) -> float:
        if prop_id == cv2.CAP_PROP_FPS:
            return self._fps
        if prop_id == cv2.CAP_PROP_FRAME_WIDTH:
            return float(self._width)
        if prop_id == cv2.CAP_PROP_FRAME_HEIGHT:
            return float(self._height)
        if prop_id == cv2.CAP_PROP_FRAME_COUNT:
            return float(self._total_frames)
        return 0.0

    def read(self):
        if self._idx >= self._readable_frames:
            return False, None
        self._idx += 1
        return True, np.zeros((self._height, self._width, 3), dtype=np.uint8)

    def release(self) -> None:
        return None


class _EmptyDetector:
    device_warnings: list[str] = []

    def track_frame(self, frame) -> list[TrackDetection]:
        return []


class _SingleVehicleDetector:
    device_warnings: list[str] = []

    def track_frame(self, frame) -> list[TrackDetection]:
        return [
            TrackDetection(
                track_id=1,
                centroid=(160.0, 120.0),
                bbox_xyxy=(140.0, 100.0, 180.0, 140.0),
                class_name="car",
                confidence=0.9,
            )
        ]


class UnavailableMeasurementTests(unittest.TestCase):
    def _line_config(self, window_s: float = 10.0) -> dict:
        return {
            "window_s": window_s,
            "directional_lines": [
                {
                    "line_id": "west_in",
                    "p1": [100, 0],
                    "p2": [100, 240],
                    "direction": "incoming",
                    "edge_id": "A_B",
                },
                {
                    "line_id": "north_out",
                    "p1": [200, 0],
                    "p2": [200, 240],
                    "direction": "outgoing",
                    "edge_id": "B_B_N",
                },
            ],
        }

    def test_positive_duration_with_zero_readable_frames_reports_null(self):
        with tempfile.TemporaryDirectory() as tmp:
            video_path = Path(tmp) / "unreadable.mp4"
            video_path.write_bytes(b"placeholder")
            fake_cap = _FakeCapture(fps=10.0, total_frames=100, readable_frames=0)

            with patch("cv2.VideoCapture", return_value=fake_cap):
                result = analyze_video(
                    str(video_path),
                    "B",
                    self._line_config(window_s=10.0),
                    tracker=_EmptyDetector(),
                )

        validated = PerceptionOutput.model_validate(result)
        self.assertEqual(validated.duration_s, 10.0)
        self.assertEqual(len(validated.observations), 1)
        obs = validated.observations[0]
        self.assertIsNone(obs.vehicle_count)
        self.assertIsNone(obs.stationary_vehicles)
        self.assertIsNone(obs.incoming_vehicles_per_min)
        self.assertIsNone(obs.outgoing_vehicles_per_min)
        self.assertEqual(
            [(f.edge_id, f.vehicles_per_min) for f in obs.directional_flows],
            [("A_B", None), ("B_B_N", None)],
        )
        self.assertFalse(obs.incident_suspected)
        self.assertIsNone(obs.incident_reason)
        self.assertTrue(any("0 frames could be decoded" in w for w in validated.warnings))
        self.assertTrue(any("null" in w.lower() for w in validated.warnings))

    def test_processed_frames_with_zero_vehicles_report_zero(self):
        frames = [
            FrameTracks(timestamp_s=0.0, detections=[]),
            FrameTracks(timestamp_s=5.0, detections=[]),
            FrameTracks(timestamp_s=10.0, detections=[]),
        ]
        result = analyze_track_sequence(
            frames,
            junction_id="B",
            duration_s=10.0,
            frame_width=320,
            frame_height=240,
            config=self._line_config(window_s=10.0),
        )
        validated = PerceptionOutput.model_validate(result)
        obs = validated.observations[0]
        self.assertEqual(obs.vehicle_count, 0)
        self.assertEqual(obs.stationary_vehicles, 0)
        self.assertEqual(obs.incoming_vehicles_per_min, 0.0)
        self.assertEqual(obs.outgoing_vehicles_per_min, 0.0)
        self.assertEqual(
            [(f.edge_id, f.vehicles_per_min) for f in obs.directional_flows],
            [("A_B", 0.0), ("B_B_N", 0.0)],
        )
        self.assertFalse(obs.incident_suspected)
        self.assertIsNone(obs.incident_reason)

    def test_processed_frames_with_detected_vehicles_report_counts(self):
        frames = [
            FrameTracks(
                timestamp_s=2.0,
                detections=[
                    TrackDetection(1, (80.0, 120.0), (60, 100, 100, 140)),
                    TrackDetection(2, (150.0, 120.0), (130, 100, 170, 140)),
                ],
            ),
            FrameTracks(
                timestamp_s=8.0,
                detections=[
                    TrackDetection(1, (120.0, 120.0), (100, 100, 140, 140)),
                    TrackDetection(2, (150.0, 120.0), (130, 100, 170, 140)),
                ],
            ),
        ]
        result = analyze_track_sequence(
            frames,
            junction_id="B",
            duration_s=10.0,
            frame_width=320,
            frame_height=240,
            config=self._line_config(window_s=10.0),
        )
        validated = PerceptionOutput.model_validate(result)
        obs = validated.observations[0]
        self.assertEqual(obs.vehicle_count, 2)
        self.assertEqual(obs.stationary_vehicles, 1)
        self.assertEqual(obs.incoming_vehicles_per_min, 6.0)
        self.assertEqual(obs.outgoing_vehicles_per_min, 0.0)

    def test_partially_unreadable_video_reports_valid_then_null_windows(self):
        with tempfile.TemporaryDirectory() as tmp:
            video_path = Path(tmp) / "partial.mp4"
            video_path.write_bytes(b"placeholder")
            # 20s video at 10 fps = 200 frames, but only first 50 frames (5s) are readable.
            fake_cap = _FakeCapture(fps=10.0, total_frames=200, readable_frames=50)

            with patch("cv2.VideoCapture", return_value=fake_cap):
                result = analyze_video(
                    str(video_path),
                    "B",
                    self._line_config(window_s=10.0),
                    tracker=_SingleVehicleDetector(),
                )

        validated = PerceptionOutput.model_validate(result)
        self.assertEqual(len(validated.observations), 2)

        first, second = validated.observations
        self.assertEqual(first.vehicle_count, 1)
        self.assertIsNotNone(first.stationary_vehicles)
        self.assertEqual(first.incoming_vehicles_per_min, 0.0)

        self.assertIsNone(second.vehicle_count)
        self.assertIsNone(second.stationary_vehicles)
        self.assertIsNone(second.incoming_vehicles_per_min)
        self.assertIsNone(second.outgoing_vehicles_per_min)
        self.assertEqual(
            [(f.edge_id, f.vehicles_per_min) for f in second.directional_flows],
            [("A_B", None), ("B_B_N", None)],
        )
        self.assertFalse(second.incident_suspected)
        self.assertIsNone(second.incident_reason)
        self.assertTrue(any("stopped early" in w for w in validated.warnings))
        self.assertTrue(any("contained no processed frames" in w for w in validated.warnings))

    def test_observation_window_gap_does_not_leak_previous_vehicles_or_fabricate_zero(self):
        # Window 1 [0, 10]: 1 vehicle; Window 2 [10, 20]: no frames; Window 3 [20, 30]: 0 vehicles
        frames = [
            FrameTracks(
                timestamp_s=5.0,
                detections=[TrackDetection(1, (80.0, 120.0), (60, 100, 100, 140))],
            ),
            FrameTracks(timestamp_s=25.0, detections=[]),
        ]
        result = analyze_track_sequence(
            frames,
            junction_id="B",
            duration_s=30.0,
            frame_width=320,
            frame_height=240,
            config=self._line_config(window_s=10.0),
        )
        validated = PerceptionOutput.model_validate(result)
        self.assertEqual(len(validated.observations), 3)

        w1, w2, w3 = validated.observations
        self.assertEqual(w1.vehicle_count, 1)
        self.assertIsNone(w2.vehicle_count)
        self.assertIsNone(w2.stationary_vehicles)
        self.assertIsNone(w2.incoming_vehicles_per_min)
        self.assertIsNone(w2.outgoing_vehicles_per_min)
        self.assertFalse(w2.incident_suspected)
        self.assertEqual(w3.vehicle_count, 0)
        self.assertEqual(w3.stationary_vehicles, 0)
        self.assertEqual(w3.incoming_vehicles_per_min, 0.0)


if __name__ == "__main__":
    unittest.main()
