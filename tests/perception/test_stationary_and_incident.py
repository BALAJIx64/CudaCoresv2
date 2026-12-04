"""Tests for stationary duration tracking and conservative incident heuristics."""

import unittest

from backend.contracts import PerceptionOutput
from backend.perception.analytics import FrameTracks, TrackDetection, analyze_track_sequence


class StationaryAndIncidentTests(unittest.TestCase):
    def test_no_frames_have_unknown_measurements(self):
        result = analyze_track_sequence([], junction_id="B", duration_s=60,
                                        frame_width=400, frame_height=200,
                                        config={"directional_lines": [{
                                            "line_id": "in", "p1": [100, 0], "p2": [100, 200],
                                            "direction": "incoming", "edge_id": "A_B"}]})
        obs = result["observations"][0]
        self.assertIsNone(obs["vehicle_count"])
        self.assertIsNone(obs["stationary_vehicles"])
        self.assertIsNone(obs["incoming_vehicles_per_min"])
        self.assertIsNone(obs["outgoing_vehicles_per_min"])
        self.assertTrue(all(item["vehicles_per_min"] is None for item in obs["directional_flows"]))
        self.assertFalse(obs["incident_suspected"])
        self.assertIsNone(obs["incident_reason"])
        PerceptionOutput.model_validate(result)

    def test_decoded_empty_frame_has_zero_counts(self):
        result = analyze_track_sequence([FrameTracks(timestamp_s=0, detections=[])],
                                        junction_id="B", duration_s=60,
                                        frame_width=400, frame_height=200)
        obs = result["observations"][0]
        self.assertEqual(obs["vehicle_count"], 0)
        self.assertEqual(obs["stationary_vehicles"], 0)
        self.assertIsNone(obs["incoming_vehicles_per_min"])

    def test_moving_and_briefly_stopped_vehicles_do_not_trigger_incident(self):
        # 4 vehicles: 2 moving across the frame, 2 stopped for only 3s (< stationary_min_duration_s=5s)
        frames = []
        for t in range(0, 11):
            ts = float(t)
            dets = [
                TrackDetection(1, (10.0 + t * 20.0, 50.0), (0, 40, 20, 60)),
                TrackDetection(2, (10.0 + t * 18.0, 90.0), (0, 80, 20, 100)),
            ]
            if t >= 7:
                # Stationary for 3 seconds (t=7..10)
                dets.append(TrackDetection(3, (200.0, 120.0), (190, 110, 210, 130)))
                dets.append(TrackDetection(4, (240.0, 120.0), (230, 110, 250, 130)))
            frames.append(FrameTracks(timestamp_s=ts, detections=dets))

        result = analyze_track_sequence(
            frames,
            junction_id="B",
            duration_s=10.0,
            frame_width=400,
            frame_height=200,
            config={"window_s": 10.0, "stationary_min_duration_s": 5.0},
        )
        PerceptionOutput.model_validate(result)
        obs = result["observations"][0]
        self.assertEqual(obs["vehicle_count"], 4)
        self.assertEqual(obs["stationary_vehicles"], 0)
        self.assertFalse(obs["incident_suspected"])
        self.assertIsNone(obs["incident_reason"])

    def test_persistent_stationary_tracks_trigger_incident_with_warning(self):
        # 4 vehicles remain within 2px for 35 seconds
        frames = []
        for t in range(0, 36, 5):
            ts = float(t)
            jitter = 1.0 if (t % 2 == 0) else 0.0
            dets = [
                TrackDetection(1, (100.0 + jitter, 100.0), (90, 90, 110, 110)),
                TrackDetection(2, (140.0 + jitter, 100.0), (130, 90, 150, 110)),
                TrackDetection(3, (180.0 + jitter, 100.0), (170, 90, 190, 110)),
                TrackDetection(4, (220.0 + jitter, 100.0), (210, 90, 230, 110)),
            ]
            frames.append(FrameTracks(timestamp_s=ts, detections=dets))

        result = analyze_track_sequence(
            frames,
            junction_id="B",
            duration_s=35.0,
            frame_width=400,
            frame_height=200,
            config={
                "window_s": 35.0,
                "stationary_displacement_px": 12.0,
                "stationary_min_duration_s": 5.0,
                "incident_min_stationary_vehicles": 3,
                "incident_min_stationary_ratio": 0.5,
                "incident_min_duration_s": 30.0,
            },
        )
        PerceptionOutput.model_validate(result)
        obs = result["observations"][0]
        self.assertEqual(obs["vehicle_count"], 4)
        self.assertEqual(obs["stationary_vehicles"], 4)
        self.assertTrue(obs["incident_suspected"])
        self.assertIsNotNone(obs["incident_reason"])
        self.assertTrue(any("red-light" in w.lower() for w in result["warnings"]))


if __name__ == "__main__":
    unittest.main()
