# Member 1 — Perception Subsystem Report

- **Branch**: `feature/perception`
- **Subsystem**: Computer Vision and Perception (`backend/perception/`, `tests/perception/`)
- **Contract**: `backend.contracts.PerceptionOutput` (`docs/API_CONTRACT.md`)

## 1. Environment & Contract Verification

- Verified active git branch is `feature/perception`.
- Reviewed `docs/MASTER_PROMPT.md`, `docs/API_CONTRACT.md`, `docs/GIT_WORKFLOW.md`, `docs/MEMBER_1_PROMPT.md`, `backend/contracts/models.py`, `backend/contracts/topology.py`, `data/samples/README.md`, and `data/samples/perception.json`.
- Installed `pydantic>=2.10,<3` into the local Python 3.11.9 environment (`C:\Users\Ashwin Kumar L\AppData\Local\Programs\Python311Embed\python.exe`) and verified the baseline contract tests in `tests/integration/test_contracts.py` (10/10 passed).

## 2. Implemented Files

| File | Purpose |
| --- | --- |
| `backend/perception/__init__.py` | Exports `analyze_video`. |
| `backend/perception/geometry.py` | 2D segment intersection (`segments_intersect`, `signed_side`), directional line config parsing and topology validation against `EDGE_ENDPOINTS` (`parse_directional_lines`), and per-`(track_id, line_id)` crossing deduplication (`CrossingTracker`). |
| `backend/perception/analytics.py` | Windowed aggregation (`analyze_track_sequence`), vehicle count at window end, flow-rate conversion (`crossings / effective_window_s * 60`), `null` preservation for unconfigured directions, stationary duration tracking (`StationaryTracker`), conservative `incident_suspected` heuristics with red-light ambiguity warnings, and `PerceptionOutput` validation. |
| `backend/perception/detector.py` | `resolve_device` (checks `torch.cuda.is_available()` with CPU fallback), `resolve_weights_path`, and `VehicleTracker` wrapping `ultralytics.YOLO` (`yolo11n.pt`) + ByteTrack (`bytetrack.yaml`, `persist=True`) on COCO vehicle classes `(2, 3, 5, 7)`. |
| `backend/perception/pipeline.py` | Synchronous `analyze_video(video_path, junction_id, config)` with OpenCV video decoding, optional annotated MP4 output, and CLI (`python -m backend.perception.pipeline --video ... --junction ... --output ...`). |
| `backend/perception/requirements.txt` | Module-local dependencies (`pydantic>=2.10,<3`, `numpy>=1.26`, `opencv-python>=4.10`, `ultralytics>=8.3`). |
| `backend/perception/README.md` | Module setup, CLI usage, heuristic documentation, test commands, and limitations. |

## 3. Tests Added & Executed

| Test File | Coverage |
| --- | --- |
| `tests/perception/test_crossing_and_flow.py` | Crossing deduplication under oscillation, `expected_side_sign` filtering, `vehicles_per_min` calculation in a 30 s window, `null` unconfigured directions, and invalid junction-edge warnings. |
| `tests/perception/test_stationary_and_incident.py` | Moving/briefly stopped vehicle filtering vs. persistent stationary track incident flagging with red-light ambiguity warning. |
| `tests/perception/test_pipeline_contract.py` | End-to-end synthetic OpenCV MP4 + stubbed `FrameTracker` test (including annotated MP4 generation and CLI JSON output) without downloading YOLO weights, plus CPU device fallback and invalid `junction_id` rejection. |

- **Result**: `Ran 20 tests in 0.053s` — **OK** (10/10 in `tests/perception`, 10/10 in `tests/integration/test_contracts.py`).

## 4. Dependencies, Limitations & Integration Notes

- **Dependencies**: `ultralytics>=8.3` was not installed in the local embeddable Python environment during this test run; YOLO11n + ByteTrack inference was exercised via a stubbed `FrameTracker` on a synthetic OpenCV MP4.
- **Limitations**:
  - Stationary track heuristics cannot distinguish red-light queues from physical obstructions without signal phase context; `incident_suspected` is advisory only and requires human confirmation.
  - `stationary_displacement_px` is measured in image pixels and depends on camera resolution/perspective unless calibrated per clip.
  - CPU inference on long, high-FPS videos will be slower than CUDA; use `frame_stride` or `max_duration_s` for short-clip iteration.
- **Integration (Member 4)**:
  - Call `backend.perception.pipeline.analyze_video(video_path, junction_id, config)` synchronously or consume CLI JSON output.
  - Map `annotated_video_path` (local path) to `annotated_video_url` in `PerceptionResponse` for `GET /api/perception`.
- **Git Boundary**: All changes are strictly within `backend/perception/` and `tests/perception/`. Nothing has been committed or pushed.
