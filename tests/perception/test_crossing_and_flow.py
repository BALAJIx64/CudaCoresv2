"""Tests for directional line-crossing deduplication, flow units, and unmapped edges."""

import unittest

from backend.contracts import PerceptionOutput
from backend.perception.analytics import FrameTracks, TrackDetection, analyze_track_sequence
from backend.perception.geometry import CrossingTracker, DirectionalLine


class CrossingAndFlowTests(unittest.TestCase):
    def test_crossing_deduplication_ignores_oscillation_and_counts_distinct_tracks(self):
        line = DirectionalLine(
            line_id="in_west",
            p1=(100.0, 0.0),
            p2=(100.0, 200.0),
            direction="incoming",
            edge_id="A_B",
        )
        tracker = CrossingTracker([line])

        # Track 1 crosses from x=80 -> x=120 -> x=80 -> x=120: must count only once.
        self.assertEqual(tracker.update(1, (80.0, 100.0), 1.0), [])
        first = tracker.update(1, (120.0, 100.0), 2.0)
        self.assertEqual(len(first), 1)
        self.assertEqual(first[0].track_id, 1)
        self.assertEqual(tracker.update(1, (80.0, 100.0), 3.0), [])
        self.assertEqual(tracker.update(1, (120.0, 100.0), 4.0), [])

        # Track 2 crosses the same line: counted once for track 2.
        self.assertEqual(tracker.update(2, (90.0, 50.0), 2.0), [])
        second = tracker.update(2, (110.0, 50.0), 3.0)
        self.assertEqual(len(second), 1)
        self.assertEqual(second[0].track_id, 2)

    def test_expected_side_sign_filters_wrong_direction(self):
        line = DirectionalLine(
            line_id="one_way",
            p1=(100.0, 0.0),
            p2=(100.0, 200.0),
            direction="incoming",
            edge_id="A_B",
            expected_side_sign=-1,  # crossing from x < 100 (side +1) to x > 100 (side -1)
        )
        tracker = CrossingTracker([line])

        # Wrong way: x=120 (side -1) -> x=80 (side +1)
        tracker.update(10, (120.0, 100.0), 1.0)
        self.assertEqual(tracker.update(10, (80.0, 100.0), 2.0), [])

        # Right way: x=80 (side +1) -> x=120 (side -1)
        tracker.update(11, (80.0, 100.0), 1.0)
        events = tracker.update(11, (120.0, 100.0), 2.0)
        self.assertEqual(len(events), 1)

    def test_flow_units_vehicles_per_minute_in_30s_window(self):
        frames = []
        # 6 vehicles cross the incoming line at x=100 during a 30s clip.
        for i in range(6):
            tid = i + 1
            t0 = i * 4.0 + 1.0
            frames.append(
                FrameTracks(
                    timestamp_s=t0,
                    detections=[TrackDetection(tid, (80.0, 100.0), (70, 90, 90, 110))],
                )
            )
            frames.append(
                FrameTracks(
                    timestamp_s=t0 + 1.0,
                    detections=[TrackDetection(tid, (120.0, 100.0), (110, 90, 130, 110))],
                )
            )

        config = {
            "window_s": 30.0,
            "directional_lines": [
                {
                    "line_id": "west_in",
                    "p1": [100, 0],
                    "p2": [100, 200],
                    "direction": "incoming",
                    "edge_id": "A_B",
                }
            ],
        }
        result = analyze_track_sequence(
            frames,
            junction_id="B",
            duration_s=30.0,
            frame_width=400,
            frame_height=200,
            config=config,
        )
        PerceptionOutput.model_validate(result)
        self.assertEqual(len(result["observations"]), 1)
        obs = result["observations"][0]
        # 6 crossings in 30 s == 12.0 vehicles/min
        self.assertEqual(obs["incoming_vehicles_per_min"], 12.0)
        # No outgoing line configured -> must be null, never fabricated zero
        self.assertIsNone(obs["outgoing_vehicles_per_min"])
        self.assertEqual(
            obs["directional_flows"],
            [{"edge_id": "A_B", "vehicles_per_min": 12.0}],
        )

    def test_unmapped_and_invalid_edges_are_omitted_with_warnings(self):
        frames = [
            FrameTracks(
                timestamp_s=1.0,
                detections=[TrackDetection(1, (80.0, 100.0), (70, 90, 90, 110))],
            ),
            FrameTracks(
                timestamp_s=2.0,
                detections=[TrackDetection(1, (120.0, 100.0), (110, 90, 130, 110))],
            ),
        ]
        config = {
            "window_s": 60.0,
            "directional_lines": [
                {
                    "line_id": "bad_edge",
                    "p1": [100, 0],
                    "p2": [100, 200],
                    "direction": "incoming",
                    "edge_id": "C_D",  # Valid topology edge, but does NOT meet junction B
                }
            ],
        }
        result = analyze_track_sequence(
            frames,
            junction_id="B",
            duration_s=10.0,
            frame_width=400,
            frame_height=200,
            config=config,
        )
        PerceptionOutput.model_validate(result)
        obs = result["observations"][0]
        self.assertEqual(obs["directional_flows"], [])
        self.assertTrue(any("does not meet junction" in w for w in result["warnings"]))


if __name__ == "__main__":
    unittest.main()
