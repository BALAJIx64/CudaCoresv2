# Member 1 inspection and integration report

## Status

Integration is blocked before synchronization. The inspection found a mismatch
with the shared requirement that missing measurements be null. No merge was
performed, and no Member 1 implementation files were modified.

## Git inspection

- Current branch is `feature/intelligence`. Its existing Member 4 work was
  already committed as `0ec55b582015c51aa0fec144ec4c8a3a4ce2ef86`. No
  checkpoint commit was needed.
- The fetched `origin/main` is `c918bdb50de45eed3ba9ceaac567e1d19b4cc3b7`.
  Local `main` has not been advanced. The feature branch has not been merged
  with the fetched main.
- The Member 1 changes relative to the feature branch are confined to
  `backend/perception/` and `tests/perception/`, both owned by Member 1.
  No ownership violation or change to the shared contracts, topology, or API
  specification was found. The root backend requirements change in the combined
  main history comes from the previously merged Member 4 commit.
- Added files are the perception README, report, analytics, detector, geometry,
  pipeline and module requirements, plus three perception test files. The
  perception package initializer was modified. No files were deleted.

## Blocking contract incompatibility

In `backend/perception/analytics.py`, `analyze_track_sequence` flushes an
observation even when no frames were processed. With an empty frame sequence and
a positive duration, it returns `vehicle_count: 0` and
`stationary_vehicles: 0`, while warning that no frames were processed.
The shared contract requires missing measurements to be null rather than
fabricated zero. The result passes Pydantic shape validation, but the counts
claim measurements that were unavailable.

This was reproduced directly against the code in `origin/main`, with no
changes to the working tree. Member 1 should handle the no-frame case without
reporting measured zero counts and add regression coverage. The pipeline can
reach this path when video metadata reports duration but decoding produces no
frames. Review truncated decoding and missing-window behavior as well.

## Perception review

The code implements the required synchronous `analyze_video(video_path,
junction_id, config)` interface, local video reading, YOLO11n detection,
ByteTrack persistence, vehicle-class filtering, directional line crossings,
windowed flow rates, a stationary-track incident heuristic, optional annotated
MP4 output, and CLI JSON output. It validates output using `PerceptionOutput`
and checks junction and edge identifiers against shared topology.

Configured line crossings supply incoming, outgoing and mapped edge rates.
Unconfigured directional rates are null and unmapped edges are omitted with
warnings. Incident suspicion is heuristic and accompanied by a warning about
red-light queues. The pipeline needs calibrated counting lines for directional
measurements. Its output has not been validated from actual YOLO inference in
this environment.

The no-frame result above is a semantic contract failure even though its JSON
shape validates. Source inspection found no shared schema or topology changes.
The full perception test suite and pipeline smoke tests were not run because
the requested workflow requires stopping at a blocking incompatibility before
merging. The published Member 1 report describes stub-tracker synthetic tests;
those are not current-run results.

## Environment and test results

- Existing integration and contract suite: 17 tests passed on Python 3.11.9
  before the remote inspection. A Starlette test-client deprecation warning
  concerning `httpx` was emitted.
- `nvidia-smi` detected an NVIDIA RTX 5070 laptop GPU with 8,151 MiB reported
  memory and driver 621.40. Its CUDA driver capability is not proof of PyTorch
  CUDA compatibility. PyTorch is absent from the isolated Python environment,
  so PyTorch CUDA availability and inference remain unverified.
- No prerecorded video or model weights were found in the project's
  `data/videos/` or `models/perception/` directories. The detector expects
  YOLO11n weights, normally `models/perception/yolo11n.pt` or the
  `yolo11n.pt` model name, and the module requirements include OpenCV, NumPy,
  Ultralytics and Pydantic. No actual video processing was performed.

## Integration work remaining

After Member 1 corrects and publishes the incompatibility, inspect the new
changes, run its tests and validate generated perception output. Then synchronize
the branches non-destructively and add a Member 4-owned adapter that exposes
validated real outputs alongside clearly labeled mock output. Handle local
annotated paths safely, keep processing off the API and simulator worker, and
require explicit mapping and human confirmation before observations configure
simulation demand or incidents. Verify GPU support with the installed PyTorch
build and a suitable prerecorded clip before claiming accelerated inference.

This report is the only new file created during the inspection. No commits,
pushes, remote setting changes, shared contract edits, or integration changes
were made in this phase.

## Follow-up inspection on 4 December 2026

Fetched `origin/main` at `01a6c163187c3639dc3617ce25fb7ae5cda8ed70`.
It adds Member 3's frontend, but contains no perception changes since
`c918bdb50de45eed3ba9ceaac567e1d19b4cc3b7`. Remote
`feature/perception` remains at `20de9ae5293e9eae2f74bfcbebc8c4c5dd535b0d`.
The no-frame reproduction still returns zero vehicle and stationary counts.
A processed empty frame also returns zero counts, which is appropriate for an
observed empty frame. Missing directional flow remains null. The no-frame result
reports no incident suspicion, but its zero counts still violate the contract.

The requested conditional merge and application integration remain blocked.
Existing local main and feature branches were not changed. The official YOLO11n
weights were downloaded to the ignored `models/perception/yolo11n.pt`. A
prerecorded traffic clip by Matthias Groeneveld was downloaded to the ignored
`data/videos/pexels_3002736.mp4`. Its source is
https://www.pexels.com/video/traffic-in-an-intersecting-road-3002736/ and
Pexels states its videos are free to use under https://www.pexels.com/license/.
No vehicle inference result is claimed in this follow-up.

Independent environment preparation completed in the existing Python 3.11
environment. Installed OpenCV 5.1.0 and Ultralytics 8.4.226 while retaining
PyTorch 2.11.0+cu128 and torchvision 0.26.0+cu128. `pip check` passed, CUDA
was available, a CUDA tensor operation returned 6.0, and torchvision GPU NMS
returned the expected index. The downloaded YOLO11n weights loaded as a
`DetectionModel`. OpenCV opened the clip, read its first 1920×1080 frame,
and reported 400 frames at approximately 23.976 fps. The 17 existing
integration and contract tests passed again. The test client emitted a
Starlette deprecation warning concerning `httpx`.

The application was not launched or connected to real perception output
because the explicit pre-merge compatibility gate failed. No corrected
Member 1 commit was present in the fetched branch. Actual GPU model inference,
generated perception JSON, annotated video and new adapter tests remain
pending the correction and subsequent merge.

## Authorized correction and execution

The user authorized a limited correction in Member 1's ownership boundary.
Local main and feature/intelligence were fast-forwarded to
`01a6c163187c3639dc3617ce25fb7ae5cda8ed70`. The existing Member 4
checkpoint and this report were preserved.

The targeted change in `backend/perception/analytics.py` returns null counts
and rates when no frames are processed, with no incident reason or directional
flows. It preserves zero counts for successfully decoded empty frames.
`tests/perception/test_stationary_and_incident.py` adds regression tests for
both conditions. The shared contracts were not changed. Member 1 should
synchronize this correction before making overlapping changes.

The 400-frame Pexels clip identified above was processed with YOLO11n and
ByteTrack, CUDA device 0, and frame stride 3. The full clip took 26.80 seconds
in the measured CLI run and yielded a 16.683-second observation. At the last
observation, three tracked vehicles were visible, one was stationary, and no
incident was suspected. Directional flows were unavailable because no counting
lines or topology mapping were calibrated. The generated JSON validates as
`PerceptionOutput` at `data/processed/perception_actual.json`. The annotated
recording is `data/processed/traffic_annotated.mp4`; both are ignored by Git.

A separate three-second run explicitly inspected the Ultralytics predictor
device and confirmed `cuda:0`. Its tracking pass processed 24 sampled frames
and observed seven unique track IDs, with zero to four tracked detections per
sampled frame. This is a technical smoke test, not an accuracy evaluation.
The first attempted run exposed the missing `lap` ByteTrack dependency.
`lap 0.5.14` was installed in the isolated environment, and the run succeeded.

The offline adapter validates configured JSON from `data/processed/` and
serves it through `GET /api/perception`. A fixed endpoint serves an associated
MP4 only when it resolves inside the processed-data directory. Invalid or
missing configured JSON produces an error; leaving the environment variable
unset selects the labeled mock fixture. Simulation remains fixture-backed.

Real HTTP checks returned 200 for health, perception, scenarios, API docs and
the annotated video. Start, state, events, decisions, metrics, pause, resume,
stop and WebSocket message delivery were exercised against the running server.
The perception suite passed 12 tests and the integration suite passed 21.
`pip check` and `git diff --check` passed. The existing Starlette/httpx
test-client deprecation warning remains.

Run and setup instructions are in `docs/INTELLIGENCE.md`. Real SUMO
integration, clip-specific calibration, confirmed observation-to-scenario
mapping and measured baseline/AI comparison remain future integration work.
