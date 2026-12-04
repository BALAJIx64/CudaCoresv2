# Contributing to TrafficGrid AI

TrafficGrid AI is developed by Team CudaCores for the COMPUTE 50 Hackathon.

This repository follows a strict modular ownership model designed to enable four developers and their AI coding agents to work simultaneously without code conflicts, contract inconsistencies or integration failures.

---

## 1. Team Ownership and Branching Model

| Contributor | Subsystem | Feature Branch | Owned Directories |
|---|---|---|---|
| Member 1 | Computer Vision and Perception | `feature/perception` | `backend/perception/`, `models/perception/`, `tests/perception/` |
| Member 2 | Traffic Simulation and Control | `feature/simulation` | `backend/simulation/`, `tests/simulation/` |
| Member 3 | Frontend and Visualization | `feature/frontend` | `frontend/` |
| Member 4 | Multi-Agent Intelligence, Backend and Integration | `feature/intelligence` | `backend/agents/`, `backend/analytics/`, `backend/api/`, `backend/core/`, `backend/contracts/`, `tests/integration/`, `scripts/`, shared root files, `backend/main.py`, `backend/requirements.txt`, `data/samples/`, `docs/` |

Member 4 is the integration coordinator and maintainer of shared repository infrastructure.

### Invariant Rules

1. **Never commit directly to main.**

   All implementation changes must originate from the assigned feature branch and enter `main` through a reviewed pull request.

2. **Strict directory ownership.**

   Each contributor may read the entire repository but may modify files only within their assigned directories.

3. **No cross-module modifications.**

   If another subsystem requires a change, communicate the requirement to its owner. Do not implement the change independently.

4. **Shared contract protection.**

   Members 1, 2 and 3 must not independently modify shared contracts, topology definitions, API specifications, application entry points or integration fixtures.

5. **Never alter Git remote configuration.**

   Do not change repository remotes, force-push, delete shared branches, rewrite published history or perform destructive Git operations.

6. **No unauthorized architecture changes.**

   Contributors and AI coding agents must not replace the agreed frameworks, redesign module boundaries or introduce incompatible communication protocols.

---

## 2. Subsystem Responsibilities

### Member 1 — Computer Vision and Perception

Branch: `feature/perception`

Responsibilities:

- Prerecorded traffic video processing.
- YOLO-based vehicle detection.
- ByteTrack-based vehicle tracking.
- Vehicle classification and counting.
- Traffic density estimation.
- Potential incident detection.
- Generation of contract-compliant perception outputs.
- Perception-specific testing.

Restrictions:

- Do not implement traffic signal control.
- Do not directly modify simulation state.
- Do not implement backend API endpoints.
- Do not modify shared Pydantic models.
- Do not commit large videos, model weights or training datasets.

### Member 2 — Traffic Simulation and Control

Branch: `feature/simulation`

Responsibilities:

- SUMO road network implementation.
- Four-junction topology configuration.
- TraCI integration.
- Vehicle demand generation.
- Traffic signal execution.
- Simulated incidents and emergency vehicles.
- Simulation state generation.
- Command execution and acknowledgement.
- Fixed-time baseline simulation.
- Simulation-specific testing.

Restrictions:

- Do not independently change shared junction, edge or movement identifiers.
- Do not implement multi-agent decision-making policies.
- Do not directly modify frontend files.
- Do not bypass safety requirements.
- Do not change shared command schemas.

The simulation subsystem executes valid commands. The intelligence subsystem determines which commands should be proposed.

### Member 3 — Frontend and Visualization

Branch: `feature/frontend`

Responsibilities:

- React and TypeScript application.
- Traffic command centre dashboard.
- Road network visualization.
- Video analytics interface.
- Simulation controls.
- Agent activity visualization.
- Incident and decision management.
- Operator approval interface.
- Performance analytics.
- REST API and WebSocket client integration.

Restrictions:

- Do not modify Python backend files.
- Do not create competing backend implementations.
- Do not invent API endpoints or incompatible payload structures.
- Do not implement authoritative traffic control decisions in the frontend.
- Do not present mock measurements as actual experimental results.

Mock data must be clearly identified and compatible with the shared fixtures.

### Member 4 — Multi-Agent Intelligence and Integration

Branch: `feature/intelligence`

Responsibilities:

- Collaborative junction agents.
- Congestion prediction.
- Signal optimization policies.
- Emergency vehicle prioritization.
- Route recommendation.
- Agent coordination and conflict resolution.
- Safety validation.
- Human authorization workflow.
- FastAPI backend.
- WebSocket communication.
- Performance evaluation.
- Shared contracts and topology maintenance.
- Integration testing.
- Repository maintenance and pull request review.

Member 4 must coordinate with the relevant subsystem owner before changing that subsystem's implementation.

---

## 3. Protected Shared Files

The following files and directories are centrally maintained by Member 4:

```text
AGENTS.md
CONTRIBUTING.md
README.md
.gitignore
.env.example

backend/main.py
backend/requirements.txt
backend/contracts/
backend/core/
backend/api/

data/samples/
docs/
tests/integration/
scripts/
```

Members 1, 2 and 3 must not modify these paths independently.

Changes to shared contracts require:

1. A documented technical requirement.
2. Agreement from affected subsystem owners.
3. Implementation by Member 4.
4. Updated fixtures and documentation.
5. Successful contract validation.
6. Communication of the updated contract version to all members.

Never silently introduce breaking changes.

---

## 4. Mandatory Project Documentation

Before implementing any module, contributors and AI coding agents must read:

```text
AGENTS.md
CONTRIBUTING.md
docs/MASTER_PROMPT.md
docs/API_CONTRACT.md
docs/GIT_WORKFLOW.md
docs/MEMBER_<NUMBER>_PROMPT.md
backend/contracts/models.py
backend/contracts/topology.py
data/samples/README.md
```

The executable contracts, topology definitions and validated fixtures establish the current implementation interfaces.

If documentation and executable contracts disagree, stop and report the inconsistency to Member 4. Do not independently resolve it by changing shared files.

---

## 5. Git Workflow

### Step 1 — Clone the Repository

```powershell
git clone https://github.com/BALAJIx64/CudaCoresv2.git
cd CudaCoresv2
```

### Step 2 — Switch to the Assigned Branch

The feature branches already exist remotely.

Member 1:

```powershell
git switch --track origin/feature/perception
```

Member 2:

```powershell
git switch --track origin/feature/simulation
```

Member 3:

```powershell
git switch --track origin/feature/frontend
```

Member 4:

```powershell
git switch --track origin/feature/intelligence
```

If the local branch already exists, use `git switch` followed by the branch name.

Verify the current branch:

```powershell
git branch --show-current
git status
```

Never develop on `main`.

### Step 3 — Synchronize Before Development

Ensure the working tree is clean or that existing work has been safely committed.

```powershell
git fetch origin
git pull --ff-only
git merge origin/main
```

If a merge conflict occurs in a protected or unowned file, stop and contact Member 4.

Do not allow AI coding agents to resolve cross-module conflicts automatically.

### Step 4 — Implement Against Shared Contracts

Use the exact schemas, identifiers, interfaces and payload structures defined in the repository.

Use `data/samples/` for independent module development.

Do not wait for another subsystem to become operational when validated mock data can be used instead.

### Step 5 — Run Local Tests

Backend contributors must use Python 3.11 and an isolated virtual environment.

```powershell
python -m unittest discover -s tests/integration -v
```

Run the relevant subsystem-specific tests as well.

Frontend contributors must run the available lint, test and build scripts defined in `frontend/package.json`.

At minimum, once the frontend scaffold exists:

```powershell
cd frontend
npm run build
```

Do not claim that tests passed unless they were actually executed successfully.

### Step 6 — Review Changes Before Committing

```powershell
git status --short
git diff --stat
git diff
```

Verify that all changed files belong to the assigned ownership boundary.

Stage only intended files using explicit paths.

Avoid indiscriminate staging with `git add .`.

### Step 7 — Commit with Conventional Commits

Examples:

```text
feat(perception): implement YOLO vehicle detection
feat(perception): add vehicle tracking and counting
feat(simulation): create four-junction SUMO network
feat(simulation): implement TraCI command execution
feat(frontend): implement traffic command centre
feat(agents): add collaborative congestion policies
feat(api): implement simulation websocket stream
fix(core): reject invalid signal transitions
test(simulation): validate command acknowledgements
```

### Step 8 — Push to the Assigned Feature Branch

```powershell
git push origin HEAD
```

Never push directly to `main`.

Never use force-push.

### Step 9 — Open a Pull Request

Create a pull request from the assigned feature branch into `main`.

Every pull request must contain:

- Summary of implemented functionality.
- List of affected files.
- Test commands and actual results.
- Contract compatibility status.
- New dependencies and installation requirements.
- Known limitations and unresolved issues.
- Screenshots or demonstration evidence where relevant.

Member 4 must review the pull request before merging.

Member 4's own implementation pull requests should be reviewed by another team member.

---

## 6. Dependency Management

### Python

The root backend dependency configuration is maintained by Member 4.

Members 1 and 2 must communicate new dependency requirements rather than independently modifying `backend/requirements.txt`.

Subsystem-specific dependency files may be maintained inside owned directories, subject to integration approval.

### Frontend

Member 3 owns frontend dependency management, including:

```text
frontend/package.json
frontend/package-lock.json
```

Avoid unnecessary libraries and incompatible framework changes.

### Environment Variables

Never commit real credentials, API keys or access tokens.

Use `.env.example` to document required environment variables through Member 4.

---

## 7. Data and Model Management

TrafficGrid AI is a software-only hackathon project.

The system uses prerecorded traffic footage, historical datasets and simulated traffic environments.

Rules:

- Do not assume access to live CCTV feeds or physical traffic infrastructure.
- Do not commit large video files or datasets.
- Do not commit downloaded model weights.
- Do not commit generated simulation logs or temporary output files.
- Document dataset sources, licenses and acquisition instructions.
- Keep machine-specific absolute paths out of committed code.
- Clearly distinguish prerecorded, synthetic, simulated and measured data.
- Never claim that simulated interventions were deployed on real roads.

Shared sample fixtures are maintained by Member 4.

---

## 8. Code Quality Guidelines

### Python

- Use Python 3.11-compatible syntax.
- Use type hints for public interfaces.
- Validate subsystem inputs and outputs against shared Pydantic contracts.
- Prefer modular, testable functions and classes.
- Handle exceptions explicitly.
- Release video readers and simulation connections when processing stops.
- Avoid unnecessary global mutable state.

### TypeScript and React

- Use typed components and API responses.
- Avoid unnecessary use of `any`.
- Separate presentation components from communication logic.
- Handle loading, disconnected and error states.
- Clean up WebSocket connections and event listeners.
- Keep mock data distinguishable from live backend responses.

### Simulation and Safety

- Use valid SUMO traffic signal phases.
- Preserve minimum phase durations and clearance requirements.
- Never allow conflicting traffic movements.
- Validate commands before execution.
- Return explicit acknowledgements for rejected or failed commands.
- Preserve human approval requirements for designated interventions.

---

## 9. AI Coding Agent Rules

These rules apply to Codex, Antigravity and all other automated coding tools.

Every coding agent must:

1. Read the mandatory project documentation.
2. Verify the current Git branch.
3. Identify its assigned ownership boundary.
4. Inspect existing implementations before editing.
5. Use the existing shared contracts.
6. Modify only authorized files.
7. Run relevant tests.
8. Report all changes, assumptions and limitations.
9. Request approval before changing protected files.
10. Request approval before committing or pushing changes.

Coding agents must not:

- Modify another member's subsystem.
- Replace existing project architecture without authorization.
- Create duplicate shared contracts.
- Delete existing files without approval.
- Modify Git remotes.
- Force-push or rewrite history.
- Commit secrets or large generated files.
- Fabricate test results or performance measurements.
- Silently change API schemas or topology identifiers.
- Merge pull requests without authorization.

If a requested task requires changes outside the assigned ownership boundary, report the requirement and stop that portion of the task.

---

## 10. Integration Policy

Each subsystem must be independently testable using shared fixtures.

Integration will proceed incrementally:

1. Shared contracts and topology.
2. Perception and simulation implementations.
3. Intelligence and safety validation.
4. Backend API and WebSocket integration.
5. Frontend integration.
6. End-to-end scenario testing.
7. Baseline versus optimized performance evaluation.

Member 4 coordinates integration and communicates contract updates.

No subsystem should depend on undocumented behavior from another subsystem.

---

## 11. Definition of Done

A subsystem is considered ready for integration when:

- Its implementation is complete within the agreed scope.
- All changes respect directory ownership.
- Shared contracts remain compatible.
- Relevant tests pass.
- Installation and execution instructions are documented.
- Known limitations are disclosed.
- The implementation is committed to the assigned feature branch.
- A pull request has been submitted for review.

The objective is to maintain a stable, reproducible and demonstrable TrafficGrid AI system throughout the hackathon.