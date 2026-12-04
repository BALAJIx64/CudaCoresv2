"""Measure actual SUMO simulation step time, telemetry throughput, and command latency on LOQ."""

from __future__ import annotations

import statistics
import time
import tracemalloc
from pathlib import Path

from shared.constants import AuthorizationStatus, ManagementMode
from shared.contracts import NetworkDefinition, SetSignalTimingCommand, SignalPlan, SignalPlanEntry
from simulation.engine.sumo_engine import SumoSimulatorEngine
from simulation.interface import SimulationConfig

NETWORK_JSON = Path("data/networks/urban_district_v2.network.json")


def main() -> None:
    net = NetworkDefinition.model_validate_json(NETWORK_JSON.read_text(encoding="utf-8"))
    entries = [
        SignalPlanEntry(
            junction_id=sg.junction_id,
            phase_id=sg.phases[0].phase_id,
            green_duration_s=sg.phases[0].default_green_s,
        )
        for sg in net.signal_groups
    ]
    plan = SignalPlan(plan_id="bench-plan", network_id=net.network_id, entries=entries)

    tracemalloc.start()
    eng = SumoSimulatorEngine(target_active_vehicles=200)
    eng.initialize(SimulationConfig(run_id="bench_1", network=net, seed=42, initial_signal_plan=plan))
    eng.start()
    try:
        # Warm-up 80 steps (16s) to populate district traffic
        for _ in range(80):
            eng.step()

        step_times_ms: list[float] = []
        ser_times_ms: list[float] = []
        active_counts: list[int] = []
        for _ in range(100):
            t0 = time.perf_counter()
            snap = eng.step()
            t1 = time.perf_counter()
            _ = snap.model_dump_json()
            t2 = time.perf_counter()
            step_times_ms.append((t1 - t0) * 1000.0)
            ser_times_ms.append((t2 - t1) * 1000.0)
            active_counts.append(len(snap.vehicles))

        eng.set_management_mode(ManagementMode.AI_INJECTOR)
        t_c0 = time.perf_counter()
        cmd = SetSignalTimingCommand(
            command_id="bench_cmd_1",
            run_id="bench_1",
            mode_epoch=1,
            issuing_component="benchmark",
            expected_state_sequence=snap.sequence,
            expires_at_s=snap.simulation_time_s + 30.0,
            authorization_status=AuthorizationStatus.AUTONOMOUS_APPROVED,
            junction_id=net.signal_groups[0].junction_id,
            phase_id=net.signal_groups[0].phases[-1].phase_id,
            green_duration_s=22.0,
        )
        eng.submit_command(cmd)
        eng.step()
        cmd_latency_ms = (time.perf_counter() - t_c0) * 1000.0

        _, peak_bytes = tracemalloc.get_traced_memory()
        counters = eng.get_counters()
        print(f"Active vehicles (mean/max): {statistics.mean(active_counts):.1f} / {max(active_counts)}")
        print(f"Spawned: {counters['spawned_vehicles']}, Completed: {counters['completed_trips']}")
        print(f"Step time ms (mean/p95/max): {statistics.mean(step_times_ms):.2f} / {sorted(step_times_ms)[94]:.2f} / {max(step_times_ms):.2f}")
        print(f"Snapshot JSON ser ms (mean): {statistics.mean(ser_times_ms):.2f}")
        print(f"Command submit+apply latency ms: {cmd_latency_ms:.2f}")
        print(f"Python peak traced memory MB: {peak_bytes / (1024*1024):.2f}")
    finally:
        eng.stop()
        tracemalloc.stop()


if __name__ == "__main__":
    main()
