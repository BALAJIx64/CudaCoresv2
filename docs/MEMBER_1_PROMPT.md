# Member 1 — implementation prompt
Read MASTER_PROMPT.md, API_CONTRACT.md and GIT_WORKFLOW.md in docs first. You are the coding agent for member 1. Work only on `feature/perception` and owned paths: backend/perception. Inspect branch and files before edits; do not restructure or change contracts without M4 approval.

Implement analyze_video per contract. Use YOLO11n pretrained weights, OpenCV and ByteTrack persistent tracking. Start with short clip and CPU fallback; check CUDA before assuming GPU. Count unique directional line crossings, report unmapped directions honestly, calculate windowed rates and stationary duration. Flag potential obstruction only with documented heuristic; red lights can cause stationary queues. CLI `python -m backend.perception.pipeline --video PATH --junction B --output PATH` writes JSON and optional annotated MP4. Keep video/model outputs ignored. Provide requirements.txt, README and tests for crossing deduplication, flow units, stationary logic and output schema; use synthetic tracks for tests without model downloads. First milestone one clip; four clips optional. No API or simulator edits.

## Delivery
Implement P0 first, run independent tests, document exact commands and limitations. Report files changed, actual test output, blockers and integration interface. Do not merge main. Ask before changing shared contracts.
