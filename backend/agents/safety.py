"""Revalidate proposals immediately before simulator command submission."""

from pydantic import TypeAdapter, ValidationError

from backend.contracts import Command, SimulationState

_command = TypeAdapter(Command)


def validate_command(command: dict, state: dict, proposed_at: int, last_command_at: int | None,
                     cooldown_s: int = 30, max_age_s: int = 30,
                     recovery_target: int | None = None) -> tuple[bool, str]:
    try:
        command = _command.validate_python(command)
        state = SimulationState.model_validate(state)
    except ValidationError as exc:
        return False, f"Invalid command or state: {exc}"
    now = state.simulation_time_s
    if state.mode != "ai" or state.status != "running":
        return False, "AI commands require a running AI simulation"
    if now < proposed_at or now - proposed_at > max_age_s:
        return False, "Decision is stale"
    if last_command_at is not None and now - last_command_at < cooldown_s:
        return False, "Command cooldown is active"
    if command.type != "set_green_duration":
        return False, "Rerouting is not supported"
    option = next((o for o in state.signal_options if o.junction_id == command.junction_id
                   and o.phase_id == command.phase_id), None)
    if option is None or not option.min_green_s <= command.duration_s <= option.max_green_s:
        return False, "Phase is unavailable or duration is outside its bounds"
    incident_active = any(i.junction_id == "B" and i.status == "active" for i in state.incidents)
    if recovery_target is None and not incident_active:
        return False, "Incident has cleared"
    if recovery_target is not None and (
        incident_active or not option.current_green_s < command.duration_s <= recovery_target
    ):
        return False, "Recovery timing is no longer valid"
    downstream = next((edge for edge in state.edges if edge.edge_id == "A_B"), None)
    if downstream is None or downstream.storage_capacity_vehicles is None or downstream.vehicle_count is None:
        return False, "Downstream storage is unknown"
    if downstream.vehicle_count > downstream.storage_capacity_vehicles:
        return False, "Downstream storage is exceeded"
    return True, "Validated for simulator submission"
