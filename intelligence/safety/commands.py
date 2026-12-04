"""Last gate at the engine boundary, including identity of the observed state."""
from shared.constants import AuthorizationStatus as Auth, ManagementMode


def validate_envelope(command, snapshot, capabilities, pending):
    if command.run_id != snapshot.run_id:
        return "Command belongs to another run"
    if snapshot.management_mode != ManagementMode.AI_INJECTOR or command.mode_epoch != snapshot.mode_epoch:
        return "Management mode or epoch changed"
    if command.expected_state_sequence != snapshot.sequence:
        return "Command state sequence is stale or in the future"
    if command.expires_at_s <= snapshot.simulation_time_s:
        return "Command expired"
    if command.command_id in pending:
        return "Duplicate command ID"
    if command.authorization_status not in (Auth.AUTONOMOUS_APPROVED, Auth.HUMAN_APPROVED):
        return "Command lacks authorization"
    if command.command_type == "set_signal_timing" and capabilities.supports_signal_timing:
        return None
    if command.command_type == "reroute_vehicle" and capabilities.supports_vehicle_rerouting:
        vehicle = next((v for v in snapshot.vehicles if v.vehicle_id == command.vehicle_id),None)
        if vehicle is None:
            return "Vehicle disappeared"
        if vehicle.vehicle_class in ("police","ambulance") and command.authorization_status != Auth.HUMAN_APPROVED:
            return "Emergency itinerary requires human approval"
        return None
    if command.command_type == "emergency_priority" and capabilities.supports_emergency_priority:
        vehicle = next((v for v in snapshot.vehicles if v.vehicle_id == command.vehicle_id), None)
        if vehicle is None or vehicle.state == "arrived":
            return "Emergency vehicle is not active"
        if vehicle.vehicle_class not in ("police", "ambulance"):
            return "Emergency priority requires an emergency vehicle class"
        if command.authorization_status != Auth.HUMAN_APPROVED:
            return "Emergency priority requires human approval"
        if not set(command.corridor_junction_ids) <= set(command.target_phase_ids):
            return "Emergency corridor junctions lack target phases"
        return None
    return "Unsupported command"
