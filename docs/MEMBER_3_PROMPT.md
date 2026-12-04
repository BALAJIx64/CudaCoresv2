# Member 3 — implementation prompt
Read MASTER_PROMPT.md, API_CONTRACT.md and GIT_WORKFLOW.md in docs first. You are the coding agent for member 3. Work only on `feature/frontend` and owned paths: frontend. Inspect branch and files before edits; do not restructure or change contracts without M4 approval.

Build React TypeScript Vite dashboard with five pages: Command Centre, CCTV Monitoring, Simulation Lab, Agent & Decision Centre, Performance Analytics. Use Tailwind, Recharts, Lucide and SVG network; map metre coordinates to SVG with y inversion. Render actual vehicle positions, signal phase, queue, incident, agent messages, approvals and baseline comparison. Implement scenario selection, start/pause/resume/stop, decision approve/reject. Create typed REST/WS service and mock provider using shared fixtures; explicit mock badge, no fake live feeds. Handle loading, errors, disconnect/reconnect, stale sequence and empty state. CCTV prerecorded labels and unavailable video placeholders. Show measured metrics only in real mode. Build and test `npm run build`; document npm install/dev, API base configuration. No backend edits.

## Delivery
Implement P0 first, run independent tests, document exact commands and limitations. Report files changed, actual test output, blockers and integration interface. Do not merge main. Ask before changing shared contracts.
