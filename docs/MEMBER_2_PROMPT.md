# Member 2 — implementation prompt
Read MASTER_PROMPT.md, API_CONTRACT.md and GIT_WORKFLOW.md in docs first. You are the coding agent for member 2. Work only on `feature/simulation` and owned paths: backend/simulation. Inspect branch and files before edits; do not restructure or change contracts without M4 approval.

Build SUMO network with exact shared topology, external arms and valid routes; use NETEDIT or reproducible netconvert inputs. Implement SimulationController per contract, deterministic seed, one-second stepping, state extraction, fixed-time baseline, configurable incident and safe green-duration commands. Export phase/movement mappings and scenario fixtures. Ensure A can meter movements feeding A_B; document any shared-phase tradeoffs. Use safe clearance transitions; reject invalid commands. Implement incident partial capacity approximation and recovery. Test same seed repeatability, incident schedule, invalid command rejection, state schema, baseline versus manually commanded run. Provide headless CLI demo and README with SUMO installation/SUMO_HOME instructions. Optional rerouting after core works. Do not implement agent decisions.

## Delivery
Implement P0 first, run independent tests, document exact commands and limitations. Report files changed, actual test output, blockers and integration interface. Do not merge main. Ask before changing shared contracts.
