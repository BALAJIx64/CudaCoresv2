"""Contract, topology, command lifecycle, and mode-boundary tests for Brain V2."""

import copy
import json
import unittest
from pathlib import Path

from pydantic import ValidationError

from shared.constants import (
    AuthorizationStatus,
    CommandStatus,
    IncidentSeverity,
    IncidentType,
    ManagementMode,
    VehicleClass,
)
from shared.contracts import (
    AgentMessage,
    AgentObservation,
    CommandAcknowledgement,
    DecisionRecord,
    IncidentRequest,
    InterventionProposal,
    NetworkDefinition,
    SetSignalTimingCommand,
    RerouteVehicleCommand,
    SignalPlan,
    TrafficSnapshot,
    VehicleState,
)
from simulation.adapters.mock_simulator import MockSimulator
from simulation.interface import SimulationConfig, SimulatorEngine


FIXTURE_PATH = Path(__file__).resolve().parents[2] / "data" / "fixtures" / "synthetic_sample.json"


class ContractValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.raw = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))

    def test_synthetic_fixtures_are_explicitly_labeled_and_valid(self) -> None:
        self.assertTrue(self.raw["synthetic_fixture"])
        net = NetworkDefinition.model_validate(self.raw["network"])
        SignalPlan.model_validate(self.raw["signal_plan"])
        VehicleState.model_validate(self.raw["vehicle_state"])
        snap = TrafficSnapshot.model_validate(self.raw["traffic_snapshot"])
        self.assertTrue(snap.is_mock)
        AgentObservation.model_validate(self.raw["agent_observation"])
        AgentMessage.model_validate(self.raw["agent_message"])
        InterventionProposal.model_validate(self.raw["intervention_proposal"])
        ack = CommandAcknowledgement.model_validate(self.raw["command_acknowledgement"])
        self.assertTrue(ack.is_terminal)
        DecisionRecord.model_validate(self.raw["decision_record"])
        self.assertEqual(net.network_id, "synthetic-district-sample-v2")

    def test_rejects_invalid_ids_and_network_references(self) -> None:
        bad_net = copy.deepcopy(self.raw["network"])
        bad_net["roads"][0]["to_junction_id"] = "NON_EXISTENT_J"
        with self.assertRaises(ValidationError):
            NetworkDefinition.model_validate(bad_net)

        bad_turn = copy.deepcopy(self.raw["network"])
        bad_turn["permitted_turns"][0]["from_lane_id"] = "R_J1_TO_E_0"
        with self.assertRaises(ValidationError):
            NetworkDefinition.model_validate(bad_turn)

        too_many_managed = copy.deepcopy(self.raw["network"])
        for i in range(8):
            too_many_managed["junctions"].append({
                "junction_id": f"J_EXTRA_{i}",
                "name": f"Extra {i}",
                "junction_type": "four_way",
                "is_managed": True,
                "position": {"x_m": float(i), "y_m": 0.0, "z_m": 0.0},
                "has_signal": True,
            })
        with self.assertRaises(ValidationError):
            NetworkDefinition.model_validate(too_many_managed)

    def test_rejects_prohibited_turns_and_invalid_routes(self) -> None:
        net = NetworkDefinition.model_validate(self.raw["network"])
        ok, _ = net.validate_route(["R_W_TO_J1", "R_J1_TO_N"], VehicleClass.CAR)
        self.assertTrue(ok)

        # Lorry is excluded from M_W_N in the synthetic fixture
        ok_lorry, reason = net.validate_route(["R_W_TO_J1", "R_J1_TO_N"], VehicleClass.LORRY)
        self.assertFalse(ok_lorry)
        self.assertIn("prohibited", reason.lower())

        # Disconnected / reverse turn
        ok_rev, _ = net.validate_route(["R_J1_TO_E", "R_W_TO_J1"])
        self.assertFalse(ok_rev)

        # Unknown road
        ok_unk, _ = net.validate_route(["R_UNKNOWN"])
        self.assertFalse(ok_unk)

    def test_command_status_transitions(self) -> None:
        self.assertTrue(CommandAcknowledgement.is_valid_transition(CommandStatus.RECEIVED, CommandStatus.ACCEPTED))
        self.assertTrue(CommandAcknowledgement.is_valid_transition(CommandStatus.ACCEPTED, CommandStatus.APPLIED))
        self.assertFalse(CommandAcknowledgement.is_valid_transition(CommandStatus.APPLIED, CommandStatus.CANCELLED))
        self.assertFalse(CommandAcknowledgement.is_valid_transition(CommandStatus.REJECTED, CommandStatus.ACCEPTED))

    def test_mock_simulator_protocol_modes_duplicates_and_staleness(self) -> None:
        net = NetworkDefinition.model_validate(self.raw["network"])
        sim = MockSimulator()
        self.assertIsInstance(sim, SimulatorEngine)
        self.assertTrue(sim.get_capabilities().is_mock)

        sim.initialize(SimulationConfig(run_id="run_test_1", network=net, initial_mode=ManagementMode.MANUAL))
        sim.start()
        snap0 = sim.get_snapshot()
        self.assertTrue(snap0.is_mock)
        self.assertEqual(snap0.management_mode, ManagementMode.MANUAL)

        # MANUAL mode must reject AI commands
        manual_cmd = SetSignalTimingCommand(
            command_id="cmd_1",
            run_id="run_test_1",
            mode_epoch=0,
            issuing_component="coordinator",
            expected_state_sequence=0,
            expires_at_s=30.0,
            authorization_status=AuthorizationStatus.AUTONOMOUS_APPROVED,
            junction_id="J_1",
            phase_id="p_main_ew",
            green_duration_s=35.0,
        )
        ack_manual = sim.submit_command(manual_cmd)
        self.assertEqual(ack_manual.status, CommandStatus.REJECTED)

        # Switch to AI_INJECTOR
        epoch = sim.set_management_mode(ManagementMode.AI_INJECTOR)
        self.assertEqual(epoch, 1)

        # Duplicate command_id (cmd_1 was already recorded as rejected)
        ack_dup = sim.submit_command(manual_cmd.model_copy(update={"mode_epoch": epoch}))
        self.assertEqual(ack_dup.status, CommandStatus.REJECTED)
        self.assertIn("Duplicate", ack_dup.reason)

        # Stale snapshot sequence
        sim.step()  # sequence is now 1, time is 0.2
        stale_cmd = SetSignalTimingCommand(
            command_id="cmd_stale",
            run_id="run_test_1",
            mode_epoch=epoch,
            issuing_component="coordinator",
            expected_state_sequence=0,
            expires_at_s=30.0,
            authorization_status=AuthorizationStatus.AUTONOMOUS_APPROVED,
            junction_id="J_1",
            phase_id="p_main_ew",
            green_duration_s=35.0,
        )
        self.assertEqual(sim.submit_command(stale_cmd).status, CommandStatus.EXPIRED)

        # Pending approval cannot be submitted directly
        unauth_cmd = stale_cmd.model_copy(update={
            "command_id": "cmd_unauth",
            "expected_state_sequence": 1,
            "authorization_status": AuthorizationStatus.PENDING_APPROVAL,
        })
        self.assertEqual(sim.submit_command(unauth_cmd).status, CommandStatus.REJECTED)

        # Valid command is accepted, then applied on step
        valid_cmd = stale_cmd.model_copy(update={"command_id": "cmd_ok", "expected_state_sequence": 1})
        self.assertEqual(sim.submit_command(valid_cmd).status, CommandStatus.ACCEPTED)
        sim.step()
        self.assertEqual(sim.get_command_status("cmd_ok").status, CommandStatus.APPLIED)

        # Switching back to MANUAL cancels pending commands
        pending_cmd = stale_cmd.model_copy(update={"command_id": "cmd_pending", "expected_state_sequence": 2})
        self.assertEqual(sim.submit_command(pending_cmd).status, CommandStatus.ACCEPTED)
        sim.set_management_mode(ManagementMode.MANUAL)
        self.assertEqual(sim.get_command_status("cmd_pending").status, CommandStatus.CANCELLED)

        # Invalid reroute rejected
        sim.set_management_mode(ManagementMode.AI_INJECTOR)
        bad_reroute = RerouteVehicleCommand(
            command_id="cmd_bad_route",
            run_id="run_test_1",
            mode_epoch=3,
            issuing_component="coordinator",
            expected_state_sequence=2,
            expires_at_s=30.0,
            authorization_status=AuthorizationStatus.AUTONOMOUS_APPROVED,
            vehicle_id="mock_veh_1",
            new_route_road_ids=["R_J1_TO_E", "R_W_TO_J1"],
        )
        self.assertEqual(sim.submit_command(bad_reroute).status, CommandStatus.REJECTED)

    def test_ground_truth_incident_separation_from_agent_observation(self) -> None:
        net = NetworkDefinition.model_validate(self.raw["network"])
        sim = MockSimulator()
        sim.initialize(SimulationConfig(run_id="run_inc", network=net))
        truth = sim.create_incident(IncidentRequest(
            incident_type=IncidentType.ACCIDENT,
            affected_road_ids=["R_W_TO_J1"],
            severity=IncidentSeverity.HIGH,
            cause_label="privileged_two_car_collision",
        ))
        self.assertEqual(truth.cause_label, "privileged_two_car_collision")

        # AgentObservation strictly forbids privileged cause_label
        obs_payload = copy.deepcopy(self.raw["agent_observation"])
        obs_payload["cause_label"] = truth.cause_label
        with self.assertRaises(ValidationError):
            AgentObservation.model_validate(obs_payload)

    def test_backend_app_routes_exist(self) -> None:
        from backend.main import app
        paths = {route.path for route in app.routes}
        self.assertIn("/api/v1/health", paths)
        self.assertIn("/api/v1/capabilities", paths)
