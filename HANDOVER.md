# Brain V2 agent handover

## Final Integration & Hackathon Release Checkpoint

- **Branch integration readiness:** Verified `origin/main` (`f1486e6`) is a direct ancestor of `feature/intelligence` (`0` commits behind, `0` conflicts) with zero changes to Member 1's protected simulation/world/asset files (`simulation/`, `frontend/src/world/`, `frontend/src/simulation/`, `CameraRig.tsx`, `frontend/public/`, `data/networks/`).
- **Live SUMO 15-step rehearsal (`run_id: b8a2cb86add449329a6050634e3dc85c`, `eclipse-sumo-traci 1.29.0`, `is_mock: false`):**
  - Verified live traffic movement (`149`–`150` active vehicles, `102` moving at `t=129.6s`) in `MANUAL` mode.
  - Introduced `road_blockage` (`inc_c9fc12eb65`, severity `high`) on `R_M2_M1` at `132.4s`; observed `perception_agent` flagging `blocked_roads: ["R_M2_M1"]`, `incident_agent` classifying `persistent_disruption` (`road_closure_or_blockage`, `evidence_score: 1.0`) at `134.0s`, and `signal_agent` / `prediction_agent` collaborative messages.
  - Enabled `AI_INJECTOR` (epoch `3`): observed `56` decision traces (`25 applied`, `26 rejected`, `3 failed`, `2 awaiting approval`, `0` safety violations); approved two pending decisions to `scheduled`; and observed `applied_interventions: 28`, `rejected_interventions: 36`, `safety_violations: 0` on `/api/v1/metrics/observed`.
  - Cleared `inc_c9fc12eb65` (`status: resolved`), verified incident clearance (`0` remaining) and full lifecycle recovery (`R_M2_M1` reached `recovery` at `180.8s`), inspected ML fallback status (`ml_active` loaded models `brain-queue-10s` and `brain-incident-hgbc`, flagging CPU `>120 ms` step fallbacks honestly), and restored `MANUAL` mode cleanly.
- **Release docs & screenshots:** Updated `README.md` and `docs/screenshots/` (`home_page.png`, `simulation_page.png`, `agents_page.png`, `analytics_page.png`) for the Cyber Serif A.T.L.A.S release. Local untracked datasets (`data/ml/runs/`, `data/ml/incident_*`) and `.joblib` artifacts remain preserved locally without being committed.
- **Pause-for-tests note:** Under heavy host CPU contention (e.g., running parallel SUMO tests during `pytest`), the live server's 5-second telemetry watchdog (`backend/runtime/owner.py`) can fault the live background run; pausing/stopping extra load or restarting the live run restores `status: ok`.

## Cyber Serif Simulation unification & UI polish checkpoint

- **Simulation UI unification:** Synchronized the `/simulation` chrome (`App.tsx` header, `ToolRail.tsx`, `InspectionPanel.tsx`, `BottomControlBar.tsx`, and `SimulationPage.tsx` HUD pill / Telemetry & Perf modal) with the Cyber Serif design system using scoped styles in `frontend/src/controls/simulation-cyber.css` and neutral `#050505` / `#ebebeb` ground tokens in `frontend/src/index.css`.
- **Shared theme sync:** Connected the `/simulation` header toggle and `Dashboard` (`console.tsx`) via `brain-cyber-theme` localStorage and the `atlas-theme-change` window event so Light (`#f6f4ef` / `#fffcf8`) and Midnight (`#050505` / `#0d0d0d`) themes stay synchronized across `/`, `/simulation`, `/agents`, and `/analytics`.
- **Home hero refinement:** Retained the eight-agent SVG network visualization in `HomePage.tsx` and `urban.css` while restraining green glow/halo bloom (`box-shadow: none`, reduced stroke opacities) and adding subtle `<animateMotion>` particles along the seven spokes (disabled under `prefers-reduced-motion`).
- **Protection of simulation & assets:** Strictly limited changes on `/simulation` to presentational styles/markup; `simulation/`, `frontend/src/world/`, `frontend/src/simulation/`, `CameraRig.tsx`, `frontend/public/`, and `data/networks/` remain completely untouched. Untracked local datasets (`data/ml/runs/`, `data/ml/incident_*`) are preserved.
- **Pre-existing header quirk:** On `/simulation`, navigating back while SUMO is already running externally still initializes the local `running` pill as `READY` while `SUMO Live` and `SIM TIME` update live; left untouched to avoid modifying simulator control state.
- **Verification:** Verified all 4 routes (`/`, `/simulation`, `/agents`, `/analytics`) in headless/live Chrome at both desktop (`1920x1080` request / `1710px` scaled layout) and `1366x768` viewports (`0` console errors, zero overlap/clipping, Light/Midnight toggle verified, Camera/Layers/Incident/Perf controls verified); `pytest` (62 passed), `vitest` (5 passed), `tsc --noEmit`, and `vite build` passed.

## A.T.L.A.S identity checkpoint

- The Home page, editorial navigation, simulation header, browser title and README use the A.T.L.A.S identity. The home hero has a responsive, illustrative eight-agent network on a neutral dark background; its animation is decorative and is not live telemetry. The favicon uses a geometric network mark.
- The simulation header changed only its visible brand and navigation; simulator and 3D world files were not changed. The remaining simulation controls have not yet received a full visual redesign.
- Python regression: 62 passed. Frontend: 5 tests passed and the production build succeeded with a bundle-size warning. The full live disruption-to-recovery rehearsal and the outstanding topology features below are not verified by those tests.

## Cyber Serif topology checkpoint

- The intelligence page contains separate physical and logical topology views. Physical connections are straight schematic lines between backend junction coordinates, not the simulator's full road geometry. Route overlays distinguish proposals from simulator acknowledgements and omit failed/rejected commands.
- The topology includes zoom and fit controls and basic road/junction selection. Pan, full directional lane geometry, stale-observation handling, recovery overlays and comprehensive live incident rehearsal remain unverified or incomplete. Logical links use recent real messages; they do not animate message pulses.
- The home and intelligence-owned pages use a dark-first Cyber Serif treatment. Simulation-owned files remain unchanged. The application has not received a complete end-to-end release rehearsal in this checkpoint.

## Editorial frontend checkpoint

- The Home route now contains a generated illustrative city hero and navigation to Simulation, Intelligence and Analytics. The source image is `frontend/src/agents/assets/city-hero.png`; it was generated for this project and is not a depiction of the SUMO district.
- Intelligence and Analytics use scoped, light-first editorial styling with a persisted Midnight alternative. Agent messages and decisions remain backend-driven. Raw payloads were removed from user-facing evidence panels. The simulation page and its existing header remain unchanged.
- The separate editorial navigation avoids the shared header's stale off-page status. Operational pages display their own connection state. The simulation header still relies on the simulator-owned status store and was observed showing READY while telemetry was live.
- The in-app browser displayed Home, Intelligence, Analytics and the existing Simulation page. The full disruption-to-recovery browser workflow has not been verified in this checkpoint. Existing real simulator decisions and acknowledgements were visible.
- Instrument Serif and Inter are requested from Google Fonts with local system fallbacks. Offline operation uses those fallbacks. The Vite bundle retains a large-chunk warning.

## Urban Intelligence frontend checkpoint

- Intelligence Centre and Performance Analytics use scoped dark and light themes, live operational metrics, readable event-derived messages, agent and category filters, approval controls, decision evidence, trend charts and time-range selection. The simulation-owned files and global styling were left unchanged.
- The in-app browser displayed live SUMO data on both redesigned pages, eight agents, applied decisions, forecast accuracy and both themes. The shared top navigation displayed Offline while the dashboard WebSocket indicator displayed live. The navigation belongs to shared infrastructure and was not changed.
- The running application was observed in AI_INJECTOR mode. Preserve the operator-selected mode. The agent conversation is generated deterministically from structured messages. Unknown message types use a generic description and technical payloads remain expandable.
- Frontend formatter tests and production build should be rerun after further edits. The Vite build emits a large JavaScript chunk warning.

Brain is a SUMO-based traffic management simulation with eight specialized agents, a shared world model, deterministic safety validation, approval gates and simulator acknowledgements. LEGION owns intelligence, backend and analytics. Member 1 owns simulation, the 3D world, simulation controls, public assets and network data. Treat those files as read-only.

## Checkpoint and environment

- Phase 10A started from feature/intelligence at 4dc2034. Origin main was f1486e6 at the last fetch.
- Existing untracked data/ml/runs contains 48 parquet files. Preserve them. data/ml/manifest.json describes the existing dataset.
- Python 3.11.16 runs from .venv-ml. Existing frontend dependencies support the production build.
- The existing live application reported SUMO 1.29.0, is_mock=false and MANUAL mode on 2026-12-05. Servers were already running at http://127.0.0.1:8000 and http://localhost:5173. Pages are /simulation, /agents and /analytics.
- If servers need starting, use `.venv-ml\Scripts\python.exe -m uvicorn backend.live:create_live_app --factory --host 127.0.0.1 --port 8000` and `npm run dev -- --port 5173` from frontend. Check existing listeners first.

## Current evidence and remaining work

- Baseline regression run passed 55 tests. The frontend production build passed with a large JavaScript chunk warning. Benchmark pairing was corrected to match seed IDs when an observation is missing, and its benchmark tests passed.
- Existing registry and evaluation records are in intelligence/ml/artifacts. Local joblib files are present. data/results/phase9_benchmark.json is present locally and ignored by Git.
- The Phase 10A incident dataset expansion, independent model comparison, full inference profiling, proactive intervention experiment, extended operational reliability run and artifact distribution are pending. The previous incident evaluation is recorded in intelligence/ml/artifacts/incident_evaluation.json and needs independent verification.
- The simulation adapter and city must remain untouched. Coordinate public telemetry or command limitations with Member 1.
- Before release, verify all three pages in a browser, real command effects and acknowledgements, forecast horizons and fallback, model provenance, reproducible installation and scientific benchmark demand matching. Preserve negative results and distinguish mock checks from SUMO execution.
- Next step is to inspect intelligence/ml/dataset.py and the existing train/test split, then generate a separate incident-focused dataset with independent seeds and untouched test runs.

## Verification

## Phase 10A.2 pilot

## Phase 10A.2 continuation

- The version 3 incident-only dataset path retains current valid readings and explicitly observed closures without requiring future forecast targets. It includes the final 60 seconds. The existing forecast path retains its original eligibility rules. Ground-truth incident IDs are stored only in offline dataset metadata, outside FEATURE_COLUMNS.
- Corrected 12-run SUMO pilot at data/ml/incident_v3_pilot contains 70,992 rows, including 66 closure rows, 204 abnormal slowdown rows and 303 ordinary-congestion rows. The dedicated road-blockage run contained 33 known-closed samples and 53 later normal samples on the same road. Individual scenario files and manifest include checksums.
- Episode matching now feeds the training report and counts separate sampled road episodes and false alerts on incident-affected roads. It does not yet match distinct overlapping ground-truth IDs or report recovery. Its metrics therefore must not be presented as independent incident-event metrics.
- The multi-disruption template combines a road blockage and a demand surge, giving only one labeled incident event. It does not validate distinct simultaneous incident episodes. Before scaling, add scenarios with distinct and repeated actual incidents and validate identity-aware matching, unknown observations and recovery semantics.
- No new classifier has been trained or promoted. Training currently filters inference scores on observation_valid, so closed-road model output also requires review. Capture command IDs and telemetry around failed SUMO reroutes before attributing their root cause.

## Expanded incident experiment

- 36 isolated 240-second SUMO runs in data/ml/incident_v3_expanded produced 212,976 observations: 211,209 normal, 881 ordinary congestion, 688 abnormal slowdown and 198 closure. The preserved manifest has per-run hashes. Separate train, validation and test sets have 12 runs and 70,992 rows each. There are eight independent test incident IDs, below the desired 30.
- The separate multi-incident run data/ml/incident_v3_multi_pilot contains two simultaneously active incident IDs on different roads. The generator now produces simultaneous blockage and lane obstruction for that scenario.
- comparison.json contains naturally distributed held-out results. Production-score threshold simulation achieved observation F1 0.326, event recall 1/8 and 37.83 false episodes/hour. Balanced forest achieved F1 0.450, event recall 3/8 and 28.70 false episodes/hour. Balanced gradient achieved F1 0.513, event recall 3/8 and 27.39 false episodes/hour. Deterministic feature baseline achieved F1 0.358, event recall 2/8 and no false episodes. The event method matches sampled alert episodes one-to-one to offline incident IDs, so it differs from prior reported metrics. Production scores are advisory and the score threshold simulation is not the live agent lifecycle. No model was promoted.
- A separate route trace in data/results/route_trace_42001.json recorded 36 applied reroutes and no failed reroutes. Other isolated runs logged internal-edge and disconnected-edge failures, but their command IDs were not captured. The SUMO snapshot adapter maps junction-internal edge IDs to a road and synthetic lane, so current telemetry cannot directly identify those internal edges. Further tracing and coordination with Member 1 remain necessary.
- The existing interactive backend was observed running in AI_INJECTOR mode; leave operator-selected mode intact. Generated datasets and results remain local and untracked.

- Starting checkpoint c13e053. A separate 12-run, 240-second actual SUMO pilot is in data/ml/incident_v2_pilot, with per-run SHA-256 hashes and scenario specifications in its manifest. It contains 52,506 retained rows: 52,108 normal, 204 abnormal slowdown, and 194 ordinary congestion. The original 48 run files remain untouched.
- The existing generator filters observations lacking valid road readings and requires complete 10/30/60-second future targets. Consequently road-blockage and multi-disruption pilot runs contain no road-closure labels and their last 60 seconds are omitted. This dataset cannot support complete closure/recovery evaluation. Preserve the pilot as diagnostic evidence.
- The old event evaluator counts at most one event per road and run, and omits false alert episodes on roads with a true event. intelligence/ml/incident_events.py supplies a separately tested episode overlap matcher, but the training pipeline has not yet been migrated to it. Ground-truth incident IDs and actual activation/clearance times need to be retained offline for independent event evaluation.
- train_incident.py previously selected raw versus hysteresis using test F1 and could overwrite the existing model. Candidate selection now uses validation F1 and training refuses an existing registry directory. A candidate registry is local to the new directory. Compare candidates against the current model on untouched independent runs before any production promotion.
- SUMO reported rejected reroutes on junction-internal edges and disconnected movements during isolated AI pilot runs. Inspect coordinator and simulator acknowledgement traces before assigning cause. The simulator implementation belongs to Member 1.
- No new model has been trained or promoted. Further incident-focused generation, fresh held-out comparison, live detection verification and recovery metrics remain pending.

`.venv-ml\Scripts\python.exe -m pytest -q`

`npm run build` from frontend.
