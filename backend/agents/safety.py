"""Revalidate proposals immediately before simulator command submission."""

from pydantic import TypeAdapter, ValidationError

from backend.contracts import Command, SimulationState
from backend.agents.coordinator import DEFAULT_POLICY, assess_phase
from backend.contracts.topology import EDGE_ENDPOINTS

_command = TypeAdapter(Command)


def validate_command(command: dict, state: dict, proposed_at: int, last_command_at: int | None,
                     cooldown_s: int = 30, max_age_s: int = 30,
                     recovery_target: int | None = None,
                     policy=DEFAULT_POLICY) -> tuple[bool, str]:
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
    if recovery_target is None:
        assessment, reason = assess_phase(state, option, policy)
        if assessment is None:
            return False, reason
        minimum = max(option.min_green_s, round(option.current_green_s * policy.min_green_fraction))
        max_drop = max(1, int(option.current_green_s * policy.max_reduction_fraction))
        if command.duration_s < minimum or not 0 < option.current_green_s - command.duration_s <= max_drop:
            return False, "Requested reduction exceeds starvation or step limits"
    else:
        if not option.current_green_s < command.duration_s <= recovery_target:
            return False, "Recovery timing is no longer valid"
        active = {i.junction_id for i in state.incidents if i.status == "active"}
        if any(EDGE_ENDPOINTS[m.split(":", 1)[1]][1] in active for m in option.movement_ids):
            return False, "A movement in this phase still serves an active incident"
    return True, "Validated for simulator submission"
