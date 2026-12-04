# TrafficGrid AI — Perception Module (`backend/perception`)

Computer Vision and Perception subsystem (Member 1) for TrafficGrid AI.
Analyzes prerecorded traffic CCTV clips using **YOLO11n + ByteTrack + OpenCV**
and outputs contract-validated JSON matching `backend.contracts.PerceptionOutput`.

## Public Interface

```python
from backend.perception.pipeline import analyze_video

result = analyze_video(
    video_path="data/videos/junction_b.mp4",
    junction_id="B",
    config={
        "window_s": 60,
        "device": "auto",  # checks torch.cuda.is_available(), falls back to cpu
        "directional_lines": [
            {
                "line_id": "west_in",
                "p1": [120, 200],
                "p2": [120, 420],
                "direction": "incoming",
                "edge_id": "A_B",
                "expected_side_sign": 1,
            },
            {
                "line_id": "north_out",
                "p1": [260, 80],
                "p2": [480, 80],
                "direction": "outgoing",
                "edge_id": "B_B_N",
            },
        ],
    },
)
```

## CLI Usage

```powershell
python -m backend.perception.pipeline `
  --video data/videos/junction_b.mp4 `
  --junction B `
  --output data/processed/perception_b.json `
  --annotated-video data/processed/junction_b_annotated.mp4
```

Optional flags: `--config PATH`, `--weights PATH`, `--device auto|cpu|cuda`,
`--window-s 60`, `--frame-stride 1`, `--max-duration-s FLOAT`.

## How It Works

1. **Detection & Tracking (`detector.py`)**:
   - Checks `torch.cuda.is_available()` before selecting CUDA; falls back to CPU with a warning when unavailable.
   - Runs YOLO11n (`yolo11n.pt` or `models/perception/yolo11n.pt`) with ByteTrack (`bytetrack.yaml`, `persist=True`) on COCO vehicle classes `(2=car, 3=motorcycle, 5=bus, 7=truck)`.
2. **Crossing Deduplication (`geometry.py`)**:
   - Computes 2D segment intersections between consecutive track centroids and configured directional lines.
   - Deduplicates per `(track_id, line_id)` so jitter or lingering on a line never double-counts a vehicle.
   - Validates `edge_id` against `backend.contracts.topology.EDGE_ENDPOINTS` and the observed `junction_id`. Unmapped or invalid edges are omitted with a warning rather than fabricating connectivity.
3. **Windowed Rates & Stationary Heuristic (`analytics.py`)**:
   - `vehicle_count`: unique tracked vehicles visible at window end.
   - `incoming_vehicles_per_min` / `outgoing_vehicles_per_min` / `directional_flows`: `crossings / effective_window_s * 60`. Unconfigured directions remain `null` (never fabricated zero).
   - `stationary_vehicles`: visible tracks whose centroid stays within `stationary_displacement_px` (default `12.0` px) for at least `stationary_min_duration_s` (default `5.0` s).
   - **Incident Heuristic**: Flags `incident_suspected = true` only when `stationary_vehicles >= incident_min_stationary_vehicles` (default `3`) AND (`stationary_ratio >= 0.5` OR `max_stationary_duration_s >= 30.0` s). Always emits a warning noting that red-light queues cannot be distinguished from obstructions without signal phase context.

## Running Tests

Tests use synthetic tracks and a synthetic OpenCV MP4 clip so they run without downloading YOLO weights:

```powershell
python -m unittest discover -s tests/perception -v
```

## Limitations

- **No live camera or TraCI coupling**: Operates strictly on prerecorded local video files and produces JSON for Member 4's scenario builder.
- **Red-light vs obstruction ambiguity**: Stationary track heuristics cannot confirm a physical accident or roadwork; human confirmation is required before configuring a SUMO incident.
- **Monocular pixel-space thresholds**: `stationary_displacement_px` depends on camera resolution and perspective unless calibrated per clip.
- **CPU inference speed**: Without CUDA, processing long high-FPS clips may be slow; use `--frame-stride` or `--max-duration-s` for fast iteration.
