import unittest

from backend.core.mock_adapters import fixture
from backend.core.network_context import CameraAssociation, NetworkContext, agent_roster, prepare_observation_mapping
from backend.core.rendering import prepare_renderer_snapshot


class NetworkFoundationTests(unittest.TestCase):
    def test_mapping_needs_confirmation_and_calibration(self):
        context = NetworkContext("local", "manual", ("B",), ("A_B",),
                                 (CameraAssociation("cam", "recording.mp4", "B", "calibration.json",
                                                    (("line1", "A_B"),)),))
        self.assertEqual(agent_roster(context), ("B",))
        payload = fixture("perception")
        with self.assertRaises(ValueError):
            prepare_observation_mapping(context, "cam", payload, 0, confirmed=False)
        mapped = prepare_observation_mapping(context, "cam", payload, 0, confirmed=True)
        self.assertEqual(mapped["directional_flows"][0]["edge_id"], "A_B")
        self.assertFalse(mapped["incident_confirmed"])
        bad = NetworkContext("local", "manual", ("B",), ("A_B",),
                             (CameraAssociation("cam", "recording.mp4", "B", None),))
        with self.assertRaises(ValueError):
            prepare_observation_mapping(bad, "cam", payload, 0, confirmed=True)

    def test_unmapped_flow_and_other_camera_are_rejected(self):
        context = NetworkContext("osm-1", "osm", ("B",), ("A_B",),
                                 (CameraAssociation("cam", "video.mp4", "B", "calibration"),))
        with self.assertRaises(ValueError):
            prepare_observation_mapping(context, "cam", fixture("perception"), 0, confirmed=True)
        with self.assertRaises(ValueError):
            prepare_observation_mapping(context, "unknown", fixture("perception"), 0, confirmed=True)

    def test_renderer_preserves_coordinates_without_inventing_geometry(self):
        state = fixture("state")
        view = prepare_renderer_snapshot(state, "test-network")
        self.assertEqual(view["vehicles"][0]["x"], state["vehicles"][0]["x"])
        self.assertIsNone(view["vehicles"][0]["heading"])
        self.assertIsNone(view["road_geometry"])
        self.assertEqual(view["incidents"][0]["edge_id"], "B_B_N")
