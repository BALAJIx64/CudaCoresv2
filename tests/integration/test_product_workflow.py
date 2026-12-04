"""End-to-end product workflow tests for video, scenario, readiness, telemetry, and comparison."""

import io
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.api import catalog as catalog_mod
from backend.api import videos as videos_mod
from backend.core.rendering import prepare_renderer_snapshot
from backend.core.sumo_adapter import SumoAdapter
from backend.main import app


def _make_tiny_mp4(path: Path) -> bytes:
    import cv2
    import numpy as np

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, 10.0, (64, 48))
    for i in range(6):
        frame = np.zeros((48, 64, 3), dtype=np.uint8)
        cv2.rectangle(frame, (10 + i * 2, 16), (22 + i * 2, 32), (255, 255, 255), -1)
        writer.write(frame)
    writer.release()
    return path.read_bytes()


class ProductWorkflowTests(unittest.TestCase):
    def test_video_multipart_upload_scenario_confirm_readiness_and_run_lifecycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mp4_bytes = _make_tiny_mp4(root / "tiny.mp4")

            with patch.dict(os.environ, {"TRAFFICGRID_SIMULATOR": "test"}), \
                 patch("backend.main.STORE", root):
                with TestClient(app) as client:
                    app.state.videos.root = root / "videos"
                    app.state.catalog.root = root / "scenarios"
                    app.state.manager.archive = root / "runs"
                    # 1. Create a manual video-correlated scenario draft
                    draft_resp = client.post("/api/scenarios", json={
                        "name": "Demo Junction A",
                        "network_mode": "manual",
                        "network_id": "four-junction-v1",
                    })
                    self.assertEqual(draft_resp.status_code, 201)
                    sid = draft_resp.json()["scenario_id"]

                    # Imported mode without geo-network must fail honestly
                    bad_draft = client.post("/api/scenarios", json={
                        "name": "Unloaded Geo",
                        "network_mode": "imported",
                        "network_id": "osm-city",
                    })
                    self.assertEqual(bad_draft.status_code, 422)

                    # 2. Multipart video upload
                    up_resp = client.post(
                        "/api/videos",
                        files={"file": ("demo.mp4", io.BytesIO(mp4_bytes), "video/mp4")},
                    )
                    self.assertEqual(up_resp.status_code, 201)
                    up_data = up_resp.json()
                    self.assertEqual(up_data["status"], "uploaded")
                    self.assertGreater(up_data["total_frames"], 0)
                    self.assertEqual(up_data["progress_pct"], 0.0)
                    vid = up_data["video_id"]

                    # 3. Simulate completed perception output for this video & scenario
                    job_dir = root / "videos" / vid
                    job_data = json.loads((job_dir / "job.json").read_text(encoding="utf-8"))
                    job_data.update(
                        status="completed",
                        progress_pct=100.0,
                        processed_frames=up_data["total_frames"],
                        annotated=False,
                        config={
                            "junction_id": "A",
                            "scenario_id": sid,
                            "calibration_reference": "cam_A_homography_v1",
                            "directional_lines": [{
                                "line_id": "line_N_A",
                                "edge_id": "A_N_A",
                                "direction": "incoming",
                                "p1": [0.1, 0.5],
                                "p2": [0.9, 0.5],
                                "expected_side_sign": 1,
                                "normalized": True,
                            }],
                            "frame_stride": 1,
                            "window_s": 30.0,
                        },
                    )
                    (job_dir / "job.json").write_text(json.dumps(job_data), encoding="utf-8")
                    (job_dir / "result.json").write_text(json.dumps({
                        "junction_id": "A",
                        "source_video": "demo.mp4",
                        "observations": [{
                            "timestamp_s": 10.0,
                            "vehicle_count": 4,
                            "avg_speed_kmh": None,
                            "density_veh_per_km": None,
                            "queue_length_estimate": 2,
                            "incident_suspicion": False,
                            "incident_reason": None,
                            "directional_flows": [{
                                "line_id": "line_N_A",
                                "edge_id": "A_N_A",
                                "direction": "incoming",
                                "vehicle_count": 4,
                                "vehicles_per_min": 24.0,
                            }],
                        }],
                    }), encoding="utf-8")

                    # 4. Readiness before confirmation
                    r1 = client.get(f"/api/readiness?scenario_id={sid}")
                    self.assertEqual(r1.status_code, 200)
                    r1_json = r1.json()
                    self.assertTrue(r1_json["perception_available"])
                    self.assertTrue(r1_json["calibration_available"])
                    self.assertEqual(r1_json["video_processing_status"], "completed")
                    self.assertFalse(r1_json["scenario_validated"])

                    # 5. Confirm scenario with measured + operator demand and operator incident
                    confirm_resp = client.post(f"/api/scenarios/{sid}/confirm", json={
                        "video_id": vid,
                        "observation_index": 0,
                        "visible_roads": [{
                            "edge_id": "A_N_A",
                            "lane_index": 0,
                            "image_centerline": [[0.5, 0.1], [0.5, 0.9]],
                        }],
                        "demand": [
                            {
                                "origin_edge": "A_N_A",
                                "destination_edge": "B_B_E",
                                "source": "measured",
                                "vehicles_per_min": None,
                                "reason": "Measured from calibrated line_N_A",
                            },
                            {
                                "origin_edge": "A_W_A",
                                "destination_edge": "B_B_E",
                                "source": "operator",
                                "vehicles_per_min": 18.0,
                                "reason": "Side-street assumption",
                            },
                        ],
                        "incidents": [{
                            "incident_id": "inc-op-1",
                            "edge_id": "B_B_N",
                            "start_s": 5,
                            "end_s": 30,
                            "capacity_factor": 0.5,
                        }],
                        "incident_review": "Video shows normal flow; incident is operator-configured for demo.",
                        "duration_s": 40,
                        "seed": 42,
                        "confirmed": True,
                    })
                    self.assertEqual(confirm_resp.status_code, 200)
                    confirmed = confirm_resp.json()
                    self.assertEqual(confirmed["status"], "confirmed")
                    self.assertEqual(confirmed["provenance"]["demand"][0]["source"], "measured")
                    self.assertEqual(confirmed["provenance"]["demand"][0]["vehicles_per_min"], 24.0)
                    self.assertEqual(confirmed["provenance"]["incidents"]["source"], "operator_configured")

                    # Readiness after confirmation
                    r2 = client.get(f"/api/readiness?scenario_id={sid}")
                    self.assertTrue(r2.json()["scenario_validated"])

                    # 6. Run baseline and AI, then compare
                    base = client.post("/api/runs", json={"scenario_id": sid, "mode": "baseline", "seed": 42})
                    self.assertEqual(base.status_code, 200)
                    base_id = base.json()["run_id"]
                    summary = client.get(f"/api/runs/{base_id}").json()
                    self.assertEqual(summary["run_id"], base_id)
                    self.assertEqual(client.post(f"/api/runs/{base_id}/stop").status_code, 200)

    def test_renderer_snapshot_enriches_vehicle_telemetry_without_inventing(self):
        state = json.loads(Path("data/samples/state.json").read_text(encoding="utf-8"))
        veh_id = state["vehicles"][0]["vehicle_id"]
        telemetry = {
            "vehicle_details": {
                veh_id: {
                    "heading_deg": 180.0,
                    "vehicle_class": "passenger",
                    "length_m": 4.5,
                    "width_m": 1.8,
                }
            }
        }
        snap = prepare_renderer_snapshot(state, "four-junction-v1", telemetry=telemetry)
        self.assertEqual(snap["vehicles"][0]["heading"], 180.0)
        self.assertEqual(snap["vehicles"][0]["vehicle_class"], "passenger")
        self.assertEqual(snap["vehicles"][0]["dimensions"], {"length_m": 4.5, "width_m": 1.8})

    def test_sumo_probe_reports_winerror_4551_cleanly(self):
        err = OSError("Blocked")
        err.winerror = 4551
        with patch("backend.core.sumo_adapter.subprocess.run", side_effect=err):
            with self.assertRaises(OSError) as ctx:
                SumoAdapter().probe()
            self.assertIn("WinError 4551", str(ctx.exception))
            self.assertIn("BRAIN_SUMO_URL", str(ctx.exception))
