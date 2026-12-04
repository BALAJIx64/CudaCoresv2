"""Contract and end-to-end synthetic video pipeline tests without model downloads."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from backend.contracts import PerceptionOutput
from backend.perception.analytics import TrackDetection
from backend.perception.detector import resolve_device
from backend.perception.pipeline import analyze_video, main


class _StubTracker:
    """Deterministic frame tracker that moves one synthetic vehicle left-to-right."""

    def __init__(self) -> None:
        self.device_warnings = ["Using synthetic test tracker."]
        self._frame_idx = 0

    def track_frame(self, frame) -> list[TrackDetection]:
        cx = 40.0 + self._frame_idx * 20.0
        self._frame_idx += 1
        return [
            TrackDetection(
                track_id=1,
                centroid=(cx, 120.0),
                bbox_xyxy=(cx - 15.0, 105.0, cx + 15.0, 135.0),
                class_name="car",
                confidence=0.95,
            )
        ]


def _write_synthetic_mp4(path: Path, *, num_frames: int = 10, fps: float = 5.0) -> None:
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, fps, (320, 240))
    assert writer.isOpened(), "Failed to create synthetic test MP4"
    try:
        for i in range(num_frames):
            frame = np.zeros((240, 320, 3), dtype=np.uint8)
            cv2.rectangle(frame, (25 + i * 20, 105), (55 + i * 20, 135), (200, 200, 200), -1)
            writer.write(frame)
    finally:
        writer.release()


class PipelineContractTests(unittest.TestCase):
    def test_resolve_device_cpu_fallback_does_not_crash(self):
        device, warnings = resolve_device("cpu")
        self.assertEqual(device, "cpu")
        self.assertEqual(warnings, [])

    def test_analyze_video_synthetic_mp4_and_annotated_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            video_path = tmp_dir / "clip.mp4"
            annotated_path = tmp_dir / "annotated.mp4"
            _write_synthetic_mp4(video_path, num_frames=10, fps=5.0)

            config = {
                "window_s": 2.0,
                "annotated_video_path": str(annotated_path),
                "directional_lines": [
                    {
                        "line_id": "west_in",
                        "p1": [120, 0],
                        "p2": [120, 240],
                        "direction": "incoming",
                        "edge_id": "A_B",
                    }
                ],
            }
            result = analyze_video(
                str(video_path),
                "B",
                config,
                tracker=_StubTracker(),
            )
            validated = PerceptionOutput.model_validate(result)
            self.assertEqual(validated.junction_id, "B")
            self.assertEqual(validated.source, "recorded_video")
            self.assertGreater(validated.duration_s, 0.0)
            self.assertEqual(validated.annotated_video_path, str(annotated_path))
            self.assertTrue(annotated_path.is_file())
            self.assertGreater(annotated_path.stat().st_size, 0)
            # Track 1 crosses x=120 once during the 2.0s clip -> 1 / 2.0 * 60 = 30.0 veh/min
            self.assertEqual(validated.observations[0].incoming_vehicles_per_min, 30.0)
            self.assertIsNone(validated.observations[0].outgoing_vehicles_per_min)

    def test_cli_writes_valid_json_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            video_path = tmp_dir / "clip.mp4"
            output_json = tmp_dir / "out" / "perception.json"
            _write_synthetic_mp4(video_path, num_frames=5, fps=5.0)

            with patch("backend.perception.pipeline.VehicleTracker", return_value=_StubTracker()):
                exit_code = main(
                    [
                        "--video",
                        str(video_path),
                        "--junction",
                        "B",
                        "--output",
                        str(output_json),
                        "--window-s",
                        "1.0",
                    ]
                )

            self.assertEqual(exit_code, 0)
            self.assertTrue(output_json.is_file())
            payload = json.loads(output_json.read_text(encoding="utf-8"))
            PerceptionOutput.model_validate(payload)

    def test_invalid_junction_raises_value_error(self):
        with self.assertRaises(ValueError):
            analyze_video("nonexistent.mp4", "Z", {})


if __name__ == "__main__":
    unittest.main()
