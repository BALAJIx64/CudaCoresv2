"""Repeatable Brain V2 demonstration scenarios (A: Congestion, B: Breakdown, C: Emergency Priority).

By default, runs against an explicitly labeled synthetic mock runtime (is_mock=True)
so it never misrepresents mock outputs as real SUMO traffic.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.runtime.owner import Runtime
from backend.runtime.replay import Scenario, network
from backend.storage.journal import Journal
from shared.constants import IncidentSeverity, IncidentType, ManagementMode, VehicleClass, VehicleLifecycleState
from shared.contracts import IncidentRequest, Point3D, VehicleState
from simulation.interface import SimulationConfig


def run_all_scenarios() -> dict:
    net = network(8)
    results = {}

    # Scenario A: Congestion management (synthetic replay)
    rt_a = Runtime(Scenario(), Journal(":memory:"), lambda s: {l.lane_id: True for r in net.roads for l in r.lanes})
    rt_a.start(SimulationConfig(network=net, run_id="demo_scenario_a"))
    rt_a.mode(ManagementMode.AI_INJECTOR)
    rt_a.step()
    results["scenario_a_congestion"] = {
        "is_mock": rt_a.world.snapshot.is_mock,
        "agents": len(rt_a.control.agents),
        "applied": rt_a.control.applied,
        "decisions": [d.record.action_type if hasattr(d.record, "action_type") else d.record.selected_intervention
                      for d in rt_a.control.decisions.values()],
    }
    rt_a.lifecycle("stop")
    rt_a.journal.close()

    # Scenario B: Breakdown & recovery (synthetic replay)
    rt_b = Runtime(Scenario(), Journal(":memory:"), lambda s: {l.lane_id: True for r in net.roads for l in r.lanes})
    rt_b.start(SimulationConfig(network=net, run_id="demo_scenario_b"))
    inc = rt_b.incident(IncidentRequest(
        incident_type=IncidentType.BREAKDOWN,
        affected_road_ids=["slow"],
        severity=IncidentSeverity.HIGH,
        cause_label="operator_demo_breakdown",
    ))
    rt_b.mode(ManagementMode.AI_INJECTOR)
    rt_b.step()
    cleared = rt_b.incident(incident_id=inc["incident_id"])
    results["scenario_b_breakdown"] = {
        "is_mock": rt_b.world.snapshot.is_mock,
        "incident_created": inc["status"],
        "incident_cleared": cleared["status"],
        "applied": rt_b.control.applied,
    }
    rt_b.lifecycle("stop")
    rt_b.journal.close()

    # Scenario C: Emergency vehicle priority + human approval
    class EmergencyDemo(Scenario):
        def get_snapshot(self):
            s = super().get_snapshot()
            s.vehicles = [VehicleState(
                vehicle_id="amb_demo_1",
                vehicle_class=VehicleClass.AMBULANCE,
                position=Point3D(x_m=150.0, y_m=0.0, z_m=0.0),
                heading_deg=90.0,
                speed_mps=12.0,
                acceleration_mps2=0.0,
                road_id="bypass",
                lane_id="bypass-0",
                destination_road_id="end",
                remaining_route=["bypass", "end"],
                state=VehicleLifecycleState.MOVING,
                simulation_time_s=s.simulation_time_s,
            )]
            return s

    rt_c = Runtime(EmergencyDemo(), Journal(":memory:"), lambda s: {l.lane_id: True for r in net.roads for l in r.lanes})
    rt_c.start(SimulationConfig(network=net, run_id="demo_scenario_c"))
    rt_c.mode(ManagementMode.AI_INJECTOR)
    pending = [d for d in rt_c.control.decisions.values() if d.record.outcome == "awaiting approval"]
    ack_status = None
    if pending:
        res = rt_c.authorize(pending[0].record.decision_id, True)
        rt_c.step()
        ack_status = rt_c.control.decisions[pending[0].record.decision_id].ack.status.value
    results["scenario_c_emergency"] = {
        "is_mock": rt_c.world.snapshot.is_mock,
        "awaiting_approval_count": len(pending),
        "final_ack_status": ack_status,
    }
    rt_c.lifecycle("stop")
    rt_c.journal.close()
    return results


if __name__ == "__main__":
    print(json.dumps(run_all_scenarios(), indent=2))
