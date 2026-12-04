"""Exercise the complete Brain product workflow against a running backend."""

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


def req(base: str, method: str, path: str, body=None, content_type="application/json"):
    data = None
    headers = {}
    if body is not None:
        if isinstance(body, (bytes, bytearray)):
            data = bytes(body)
        else:
            data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = content_type
    request = urllib.request.Request(f"{base}{path}", data=data, headers=headers, method=method)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{method} {path} -> HTTP {exc.code}: {detail}") from exc


def main():
    parser = argparse.ArgumentParser(description="Run Brain end-to-end demo workflow")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--video", default="data/videos/pexels_3002736.mp4")
    parser.add_argument("--max-duration-s", type=float, default=3.0)
    args = parser.parse_args()

    video_path = Path(args.video)
    if not video_path.is_file():
        print(f"Video not found: {video_path}", file=sys.stderr)
        sys.exit(1)

    _, health = req(args.base_url, "GET", "/api/health")
    print("1. Health:", health)

    _, draft = req(args.base_url, "POST", "/api/scenarios", {
        "name": "Demo Junction A (Video-Correlated)",
        "network_mode": "manual",
        "network_id": "four-junction-v1",
    })
    sid = draft["scenario_id"]
    print("2. Scenario draft created:", sid)

    _, uploaded = req(args.base_url, "POST", "/api/videos", body=video_path.read_bytes(), content_type="video/mp4")
    vid = uploaded["video_id"]
    print(f"3. Video uploaded: {vid} ({uploaded['total_frames']} frames)")

    _, proc = req(args.base_url, "POST", f"/api/videos/{vid}/process", {
        "junction_id": "A",
        "scenario_id": sid,
        "calibration_reference": "pexels_3002736_demo_homography_v1",
        "directional_lines": [{
            "line_id": "line_N_A",
            "edge_id": "A_N_A",
            "direction": "incoming",
            "p1": [0.15, 0.55],
            "p2": [0.85, 0.55],
            "expected_side_sign": 1,
            "normalized": True,
        }],
        "frame_stride": 2,
        "window_s": 30.0,
        "max_duration_s": args.max_duration_s,
    })
    print("4. CUDA perception queued:", proc["status"])

    while True:
        _, job = req(args.base_url, "GET", f"/api/videos/{vid}")
        print(f"   Progress: {job['status']} ({job.get('progress_pct', 0)}%, {job.get('processed_frames', 0)} frames)")
        if job["status"] == "completed":
            break
        if job["status"] == "failed":
            raise RuntimeError(f"Perception failed: {job.get('error')}")
        time.sleep(1.0)

    _, obs = req(args.base_url, "GET", f"/api/videos/{vid}/observations")
    print(f"5. Perception observations: {len(obs['observations'])} windows, annotated={job['annotated']}")

    _, confirmed = req(args.base_url, "POST", f"/api/scenarios/{sid}/confirm", {
        "video_id": vid,
        "observation_index": 0,
        "visible_roads": [{
            "edge_id": "A_N_A",
            "lane_index": 0,
            "image_centerline": [[0.5, 0.2], [0.5, 0.9]],
        }],
        "demand": [
            {
                "origin_edge": "A_N_A",
                "destination_edge": "B_B_E",
                "source": "measured",
                "vehicles_per_min": None,
                "reason": "Measured from calibrated line_N_A in pexels_3002736.mp4",
            },
            {
                "origin_edge": "A_W_A",
                "destination_edge": "B_B_E",
                "source": "operator",
                "vehicles_per_min": 20.0,
                "reason": "Operator-configured cross-street demand",
            },
        ],
        "incidents": [{
            "incident_id": "inc-demo-1",
            "edge_id": "B_B_N",
            "start_s": 5,
            "end_s": 25,
            "capacity_factor": 0.5,
        }],
        "incident_review": "Operator-configured lane blockage on B_B_N for demonstration.",
        "duration_s": 35,
        "seed": 42,
        "confirmed": True,
    })
    print("6. Scenario confirmed with provenance:", confirmed["provenance"]["incidents"]["source"])

    _, readiness = req(args.base_url, "GET", f"/api/readiness?scenario_id={sid}")
    print("7. Readiness:", json.dumps({
        "simulation_mode": readiness["simulation_mode"],
        "sumo_available": readiness["sumo_available"],
        "perception_available": readiness["perception_available"],
        "calibration_available": readiness["calibration_available"],
        "scenario_validated": readiness["scenario_validated"],
        "simulator_error": readiness["simulator_error"],
    }))


if __name__ == "__main__":
    main()
