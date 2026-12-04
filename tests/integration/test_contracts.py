import json
from pathlib import Path
import re
import unittest

from pydantic import TypeAdapter, ValidationError

from backend.contracts import (
    AgentEvent,
    Command,
    CommandResult,
    Comparison,
    Decision,
    DecisionApproval,
    DecisionBatch,
    HealthResponse,
    Metrics,
    PerceptionOutput,
    PerceptionResponse,
    RunRequest,
    RunStatus,
    ScenarioConfig,
    SimulationState,
    WebSocketEnvelope,
)
from backend.contracts.topology import EDGE_ENDPOINTS, JUNCTION_COORDINATES, MOVEMENT_JUNCTIONS

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "data" / "samples"
FIXTURE_SCHEMAS = {
    "perception": PerceptionOutput,
    "scenario": ScenarioConfig,
    "state": SimulationState,
    "command": Command,
    "command_result": CommandResult,
    "decision": Decision,
    "event": AgentEvent,
    "metrics": Metrics,
    "comparison": Comparison,
    "websocket": list[WebSocketEnvelope],
}


def fixture(name):
    return json.loads((SAMPLES / f"{name}.json").read_bytes())


class ContractTests(unittest.TestCase):
    def test_wire_fixtures_validate_and_round_trip(self):
        for name, schema in FIXTURE_SCHEMAS.items():
            with self.subTest(fixture=name):
                adapter = TypeAdapter(schema)
                value = adapter.validate_json((SAMPLES / f"{name}.json").read_bytes())
                wire_value = adapter.dump_python(value, mode="json", exclude_unset=True)
                self.assertEqual(wire_value, fixture(name))

    def test_all_documented_json_examples_match_fixtures(self):
        contract = (ROOT / "docs" / "API_CONTRACT.md").read_text(encoding="utf-8")
        examples = re.findall(r"```json\s*(.*?)\s*```", contract, flags=re.S)
        self.assertEqual(
            [json.loads(example) for example in examples],
            [fixture(name) for name in ("perception", "scenario", "state", "command")],
        )

    def test_topology_matches_specification(self):
        topology = fixture("topology")
        self.assertEqual(
            {item["junction_id"]: (item["x"], item["y"]) for item in topology["junctions"]},
            {"A": (0, 200), "B": (200, 200), "C": (0, 0), "D": (200, 0)},
        )
        self.assertEqual(len(topology["junctions"]), len(JUNCTION_COORDINATES))
        expected_edges = {
            "A_B", "B_A", "A_C", "C_A", "B_D", "D_B", "C_D", "D_C",
            "A_N_A", "A_A_N", "A_W_A", "A_A_W", "B_N_B", "B_B_N", "B_E_B", "B_B_E",
            "C_S_C", "C_C_S", "C_W_C", "C_C_W", "D_S_D", "D_D_S", "D_E_D", "D_D_E",
        }
        self.assertEqual(len(topology["edges"]), 24)
        self.assertEqual({edge["edge_id"] for edge in topology["edges"]}, expected_edges)
        self.assertEqual(set(EDGE_ENDPOINTS), expected_edges)
        for edge in topology["edges"]:
            self.assertEqual(edge["edge_id"], f'{edge["from_node"]}_{edge["to_node"]}')
            self.assertEqual(EDGE_ENDPOINTS[edge["edge_id"]], (edge["from_node"], edge["to_node"]))
        self.assertEqual(
            {key for key in MOVEMENT_JUNCTIONS if key.endswith(":A_B")},
            {"A_N_A:A_B", "A_W_A:A_B", "C_A:A_B"},
        )

    def test_scenario_state_and_decision_agree(self):
        scenario = ScenarioConfig.model_validate(fixture("scenario"))
        state = SimulationState.model_validate(fixture("state"))
        incident = scenario.incidents[0]
        self.assertEqual(state.mode, scenario.mode)
        self.assertEqual((incident.start_s, incident.end_s), (60, 180))
        self.assertLessEqual(incident.start_s, state.simulation_time_s)
        self.assertLess(state.simulation_time_s, incident.end_s)
        self.assertEqual(state.incidents[0].incident_id, incident.incident_id)
        self.assertEqual(state.incidents[0].edge_id, incident.edge_id)
        self.assertEqual(state.incidents[0].status, "active")
        demand = scenario.demand[0]
        documented_route = [demand.origin_edge, "A_B", demand.destination_edge]
        TypeAdapter(Command).validate_python({
            "command_id": "route-test", "type": "reroute",
            "vehicle_ids": ["v1"], "edge_ids": documented_route,
        })
        command = fixture("command")
        self.assertEqual(fixture("decision")["command"], command)
        self.assertEqual(fixture("command_result")["command_id"], command["command_id"])
        phase = state.signal_options[0]
        self.assertEqual((phase.junction_id, phase.phase_id), (command["junction_id"], command["phase_id"]))
        self.assertIn(command["duration_s"], range(phase.min_green_s, phase.max_green_s + 1))
        self.assertEqual(fixture("state")["metrics"], fixture("metrics"))
        self.assertEqual(state.simulation_time_s, fixture("event")["simulation_time_s"])

    def test_websocket_contains_every_payload_in_order(self):
        messages = fixture("websocket")
        expected = [fixture(name) for name in ("state", "event", "decision", "metrics")]
        expected.append({"status": expected[0]["status"]})
        self.assertEqual([message["payload"] for message in messages], expected)
        self.assertEqual([message["sequence"] for message in messages], list(range(1, 6)))
        self.assertEqual({message["run_id"] for message in messages}, {expected[0]["run_id"]})

    def test_rejects_wrong_edges_directions_and_movements(self):
        cases = [
            (ScenarioConfig, "scenario", "demand", "origin_edge", "a_w_a"),
            (SimulationState, "state", "edges", "to_node", "C"),
            (SimulationState, "state", "signal_options", "movement_ids", ["B_A:A_B"]),
            (SimulationState, "state", "signal_options", "movement_ids", ["A_B:B_D"]),
        ]
        for model, name, group, key, value in cases:
            with self.subTest(group=group, value=value):
                payload = fixture(name)
                payload[group][0][key] = value
                with self.assertRaises(ValidationError):
                    model.model_validate(payload)

    def test_rejects_invalid_incident_schedule_and_capacity(self):
        for key, value in (("end_s", 60), ("capacity_factor", 1.1)):
            with self.subTest(key=key):
                scenario = fixture("scenario")
                scenario["incidents"][0][key] = value
                with self.assertRaises(ValidationError):
                    ScenarioConfig.model_validate(scenario)

    def test_measurements_accept_null_and_reject_negative_or_coerced_counts(self):
        metrics = fixture("metrics")
        metrics["active_vehicles"] = None
        self.assertIsNone(Metrics.model_validate(metrics).active_vehicles)
        for value in (-1, True, "14"):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                Metrics.model_validate({**metrics, "active_vehicles": value})

    def test_rejects_mismatched_websocket_payloads_and_run_ids(self):
        message = fixture("websocket")[0]
        adapter = TypeAdapter(WebSocketEnvelope)
        with self.assertRaises(ValidationError):
            adapter.validate_python({**message, "type": "metrics"})
        with self.assertRaises(ValidationError):
            adapter.validate_python({**message, "run_id": "other-run"})

    def test_http_and_coordinator_shapes(self):
        scenario = fixture("scenario")
        request = RunRequest.model_validate({key: scenario[key] for key in ("scenario_id", "mode", "seed")})
        self.assertEqual(request.mode, "ai")
        self.assertEqual(HealthResponse.model_validate({"status": "ok"}).status, "ok")
        self.assertEqual(RunStatus.model_validate({"run_id": "run1", "status": "paused"}).status, "paused")
        self.assertFalse(DecisionApproval.model_validate({"approve": False}).approve)
        PerceptionResponse.model_validate({**fixture("perception"), "annotated_video_url": "/recording.mp4"})
        DecisionBatch.model_validate({"proposals": [fixture("decision")], "events": [fixture("event")]})


if __name__ == "__main__":
    unittest.main()
