"""Minimal single-threaded use of the public simulator and contract models."""
from backend.contracts.models import CommandResult, ScenarioConfig, SetGreenDurationCommand, SimulationState
from backend.simulation.controller import SimulationController
from backend.simulation.scenarios import default_scenario


def main():
    controller = SimulationController()
    try:
        baseline = ScenarioConfig.model_validate(default_scenario(mode="baseline"))
        controller.start(baseline.model_dump())
        controller.step()
        state = SimulationState.model_validate(controller.get_state())
        print(f"baseline: time={state.simulation_time_s}, status={state.status}, options={len(state.signal_options)}")

        # start closes and replaces the preceding run; use the same worker thread.
        ai = ScenarioConfig.model_validate(default_scenario(mode="ai"))
        state = SimulationState.model_validate(controller.start(ai.model_dump()))
        option = next(o for o in state.signal_options if o.junction_id == "A"
                      and any(m.endswith(":A_B") for m in o.movement_ids))
        command = SetGreenDurationCommand(command_id="manual-1", type="set_green_duration",
                                          junction_id="A", phase_id=option.phase_id,
                                          duration_s=10, reason="manual integration check")
        result = CommandResult.model_validate(controller.apply_command(command.model_dump()))
        print(f"command: phase={option.phase_id}, status={result.status}, reason={result.reason}")
        state = SimulationState.model_validate(controller.step())
        print(f"ai: time={state.simulation_time_s}, incident={state.incidents[0].status}, "
              f"edge={state.incidents[0].edge_id}, active={state.metrics.active_vehicles}, "
              f"completed={state.metrics.completed_trips}")
    finally:
        controller.close()


if __name__ == "__main__":
    main()
