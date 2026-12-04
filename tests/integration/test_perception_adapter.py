import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.core.mock_adapters import fixture
from backend.core.perception_adapter import PROCESSED_DIR, load_perceptions
from backend.main import app


class PerceptionAdapterTests(unittest.TestCase):
    def test_mock_remains_available(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIn("MOCK", load_perceptions()[0]["warnings"][-1])

    def test_actual_json_and_video_are_served(self):
        with tempfile.TemporaryDirectory(dir=PROCESSED_DIR) as folder:
            path = Path(folder)
            video = path / "annotated.mp4"
            video.write_bytes(b"test video")
            output = fixture("perception")
            output["annotated_video_path"] = str(video)
            output["observations"][0]["incoming_vehicles_per_min"] = None
            source = path / "result.json"
            source.write_text(json.dumps(output), encoding="utf-8")
            with patch.dict(os.environ, {"TRAFFICGRID_PERCEPTION_JSON": str(source)}):
                with TestClient(app) as client:
                    result = client.get("/api/perception")
                    self.assertEqual(result.status_code, 200)
                    self.assertIsNone(result.json()[0]["observations"][0]["incoming_vehicles_per_min"])
                    self.assertEqual(result.json()[0]["annotated_video_url"], "/api/perception/annotated-video")
                    self.assertEqual(client.get("/api/perception/annotated-video").content, b"test video")

    def test_missing_and_invalid_output_do_not_fall_back(self):
        with tempfile.TemporaryDirectory(dir=PROCESSED_DIR) as folder:
            source = Path(folder) / "result.json"
            with patch.dict(os.environ, {"TRAFFICGRID_PERCEPTION_JSON": str(source)}):
                with TestClient(app) as client:
                    self.assertEqual(client.get("/api/perception").status_code, 503)
                    source.write_text('{"junction_id": "Z"}', encoding="utf-8")
                    self.assertEqual(client.get("/api/perception").status_code, 503)

    def test_untrusted_paths_are_rejected(self):
        with patch.dict(os.environ, {"TRAFFICGRID_PERCEPTION_JSON": "README.md"}):
            with self.assertRaises(ValueError):
                load_perceptions()
        with tempfile.TemporaryDirectory(dir=PROCESSED_DIR) as folder:
            source = Path(folder) / "result.json"
            output = fixture("perception")
            output["annotated_video_path"] = "README.md"
            source.write_text(json.dumps(output), encoding="utf-8")
            with patch.dict(os.environ, {"TRAFFICGRID_PERCEPTION_JSON": str(source)}):
                with TestClient(app) as client:
                    self.assertNotIn("annotated_video_url", client.get("/api/perception").json()[0])
                    self.assertEqual(client.get("/api/perception/annotated-video").status_code, 404)


if __name__ == "__main__":
    unittest.main()
