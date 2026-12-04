"""Capture simulator acknowledgements and proposals for an isolated SUMO run."""
import json
from pathlib import Path

from backend.runtime.owner import Runtime
from backend.storage.journal import Journal
from shared.constants import IncidentSeverity, IncidentType, ManagementMode
from shared.contracts import IncidentRequest, NetworkDefinition
from simulation.engine.sumo_engine import SumoSimulatorEngine
from simulation.interface import SimulationConfig


def capture(output: Path):
    net = NetworkDefinition.model_validate_json(Path("data/networks/urban_district_v2.network.json").read_bytes())
    engine = SumoSimulatorEngine(target_active_vehicles=180)
    runtime = Runtime(engine, Journal(":memory:"), engine.observed_lanes)
    runtime.start(SimulationConfig(run_id="route_trace_42001", network=net, seed=42001, step_duration_s=.2))
    try:
        for _ in range(200):
            runtime.step()
        runtime.mode(ManagementMode.AI_INJECTOR)
        road = next(r.road_id for r in net.roads if r.road_id not in net.entry_gateways + net.exit_gateways)
        runtime.incident(IncidentRequest(incident_type=IncidentType.ROAD_BLOCKAGE,
                         affected_road_ids=[road], severity=IncidentSeverity.HIGH,
                         duration_s=45, cause_label="offline_route_trace"))
        for _ in range(500):
            runtime.step()
        rows = []
        for review in runtime.control.commands.values():
            if review.command and review.command.command_type == "reroute_vehicle":
                rows.append(dict(command=review.command.model_dump(mode="json"),
                                 acknowledgement=review.ack.model_dump(mode="json") if review.ack else None,
                                 proposal=review.proposal.model_dump(mode="json"),
                                 evidence=review.evidence, history=review.history))
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(rows, indent=2, default=str), encoding="utf-8")
        return rows
    finally:
        runtime.lifecycle("stop")
        runtime.journal.close()


if __name__ == "__main__":
    rows = capture(Path("data/results/route_trace_42001.json"))
    print(f"Recorded {len(rows)} reroute commands")
