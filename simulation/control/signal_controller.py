"""Safe traffic signal controller using event-driven TraCI updates and TLS subscriptions."""

from __future__ import annotations

from dataclasses import dataclass

from shared.contracts import (
    JunctionState,
    NetworkDefinition,
    SignalGroupDef,
    SignalPhaseDef,
    SignalPlan,
    SignalState,
)


@dataclass
class _JunctionSignalRuntime:
    junction_id: str
    phases: list[SignalPhaseDef]
    phase_by_id: dict[str, SignalPhaseDef]
    sumo_green_indices: dict[str, int]
    valid_transitions: set[tuple[str, str]]
    manual_durations: dict[str, float]
    active_durations: dict[str, float]
    n_links: int = 4
    current_idx: int = 0
    stage: str = "green"  # "green" | "yellow" | "all_red" | "failed"
    stage_elapsed_s: float = 0.0
    pending_target_idx: int | None = None
    last_sent_stage: str = ""
    last_sent_idx: int = -1


class SafeSignalController:
    """Manages manual and AI-adjusted signal plans with conflict-free transitions."""

    def __init__(self, network: NetworkDefinition, initial_plan: SignalPlan | None = None) -> None:
        self._network = network
        self._groups: dict[str, SignalGroupDef] = {sg.junction_id: sg for sg in network.signal_groups}
        self._runtimes: dict[str, _JunctionSignalRuntime] = {}
        self._manual_plan = initial_plan
        self._init_runtimes(initial_plan)

    def _init_runtimes(self, plan: SignalPlan | None) -> None:
        plan_map: dict[tuple[str, str], float] = {}
        if plan is not None:
            for entry in plan.entries:
                plan_map[(entry.junction_id, entry.phase_id)] = entry.green_duration_s

        self._runtimes.clear()
        for jid, sg in self._groups.items():
            p_by_id = {p.phase_id: p for p in sg.phases}
            valid_tr = {(tr.from_phase_id, tr.to_phase_id) for tr in sg.valid_transitions}
            manual_durs: dict[str, float] = {}
            sumo_idx: dict[str, int] = {}
            for i, p in enumerate(sg.phases):
                d = plan_map.get((jid, p.phase_id), p.default_green_s)
                d = max(p.min_green_s, min(p.max_green_s, d))
                manual_durs[p.phase_id] = d
                sumo_idx[p.phase_id] = i * 2
            self._runtimes[jid] = _JunctionSignalRuntime(
                junction_id=jid,
                phases=sg.phases,
                phase_by_id=p_by_id,
                sumo_green_indices=sumo_idx,
                valid_transitions=valid_tr,
                manual_durations=dict(manual_durs),
                active_durations=dict(manual_durs),
            )

    def bind_sumo_tls(self, traci_mod) -> None:
        """Bind logical phases to SUMO TLS indices and subscribe to TLS state updates."""
        import traci.constants as tc

        tls_ids = set(traci_mod.trafficlight.getIDList())
        for jid, rt in self._runtimes.items():
            if jid not in tls_ids:
                continue
            logics = traci_mod.trafficlight.getAllProgramLogics(jid)
            if logics and logics[0].phases:
                rt.n_links = len(logics[0].phases[0].state)
                green_indices = [
                    idx
                    for idx, ph in enumerate(logics[0].phases)
                    if ("G" in ph.state or "g" in ph.state)
                ]
                for i, p in enumerate(rt.phases):
                    if i < len(green_indices):
                        rt.sumo_green_indices[p.phase_id] = green_indices[i]
                    elif green_indices:
                        rt.sumo_green_indices[p.phase_id] = green_indices[0]
            traci_mod.trafficlight.subscribe(jid, [tc.TL_RED_YELLOW_GREEN_STATE])
            self._apply_sumo_green(traci_mod, rt, 0)

    def _apply_sumo_green(self, traci_mod, rt: _JunctionSignalRuntime, phase_idx: int) -> None:
        if rt.last_sent_stage == "green" and rt.last_sent_idx == phase_idx:
            return
        p = rt.phases[phase_idx]
        s_idx = rt.sumo_green_indices.get(p.phase_id, 0)
        try:
            if rt.last_sent_stage in ("yellow", "all_red", "failed"):
                traci_mod.trafficlight.setProgram(rt.junction_id, "0")
            traci_mod.trafficlight.setPhase(rt.junction_id, s_idx)
            traci_mod.trafficlight.setPhaseDuration(rt.junction_id, 1000.0)
            rt.last_sent_stage = "green"
            rt.last_sent_idx = phase_idx
        except Exception:
            pass

    def _apply_sumo_yellow(self, traci_mod, rt: _JunctionSignalRuntime) -> None:
        if rt.last_sent_stage == "yellow":
            return
        try:
            traci_mod.trafficlight.setRedYellowGreenState(rt.junction_id, "y" * rt.n_links)
            rt.last_sent_stage = "yellow"
        except Exception:
            pass

    def _apply_sumo_all_red(self, traci_mod, rt: _JunctionSignalRuntime, stage_name: str = "all_red") -> None:
        if rt.last_sent_stage == stage_name:
            return
        try:
            traci_mod.trafficlight.setRedYellowGreenState(rt.junction_id, "r" * rt.n_links)
            rt.last_sent_stage = stage_name
        except Exception:
            pass

    def set_manual_plan(self, plan: SignalPlan) -> None:
        if plan.network_id != self._network.network_id:
            raise ValueError(f"SignalPlan network_id {plan.network_id} != {self._network.network_id}")
        for entry in plan.entries:
            rt = self._runtimes.get(entry.junction_id)
            if rt is None:
                raise ValueError(f"Unknown signalized junction_id: {entry.junction_id}")
            p = rt.phase_by_id.get(entry.phase_id)
            if p is None:
                raise ValueError(f"Unknown phase_id {entry.phase_id} for {entry.junction_id}")
            if not (p.min_green_s <= entry.green_duration_s <= p.max_green_s):
                raise ValueError(
                    f"green_duration_s={entry.green_duration_s} out of bounds [{p.min_green_s}, {p.max_green_s}]"
                )
        self._manual_plan = plan
        for entry in plan.entries:
            rt = self._runtimes[entry.junction_id]
            rt.manual_durations[entry.phase_id] = entry.green_duration_s
            rt.active_durations[entry.phase_id] = entry.green_duration_s

    def restore_manual_plan(self) -> None:
        for rt in self._runtimes.values():
            rt.active_durations = dict(rt.manual_durations)
            rt.pending_target_idx = None

    def validate_phase_timing(
        self,
        junction_id: str,
        phase_id: str,
        green_duration_s: float,
    ) -> tuple[bool, str]:
        rt = self._runtimes.get(junction_id)
        if rt is None:
            return False, f"Junction {junction_id} is not signalized"
        if rt.stage == "failed":
            return False, f"Junction {junction_id} is currently in signal failure"
        p = rt.phase_by_id.get(phase_id)
        if p is None:
            return False, f"Unknown phase {phase_id} at {junction_id}"
        if not (p.min_green_s <= green_duration_s <= p.max_green_s):
            return False, f"Duration {green_duration_s}s outside [{p.min_green_s}, {p.max_green_s}]"
        cur_phase = rt.phases[rt.current_idx]
        if cur_phase.phase_id != phase_id:
            if rt.valid_transitions and (cur_phase.phase_id, phase_id) not in rt.valid_transitions:
                return False, f"Transition {cur_phase.phase_id} -> {phase_id} is not permitted"
        return True, "Valid signal timing request"

    def is_phase_timing_applied(
        self,
        junction_id: str,
        phase_id: str,
        green_duration_s: float,
    ) -> tuple[bool, str]:
        rt = self._runtimes.get(junction_id)
        if rt is None:
            return False, f"Junction {junction_id} is not signalized"
        if rt.stage == "failed":
            return False, f"Junction {junction_id} entered signal failure"
        cur_phase = rt.phases[rt.current_idx]
        if (
            rt.stage == "green"
            and cur_phase.phase_id == phase_id
            and rt.pending_target_idx is None
            and abs(rt.active_durations.get(phase_id, -1.0) - green_duration_s) <= 1e-6
        ):
            return True, f"Confirmed {phase_id} active (green={green_duration_s:.1f}s) at {junction_id}"
        return False, f"Waiting for {junction_id} transition to {phase_id} (stage={rt.stage})"

    def request_phase_timing(
        self,
        junction_id: str,
        phase_id: str,
        green_duration_s: float,
    ) -> tuple[bool, str]:
        ok, msg = self.validate_phase_timing(junction_id, phase_id, green_duration_s)
        if not ok:
            return False, msg
        rt = self._runtimes[junction_id]
        cur_phase = rt.phases[rt.current_idx]
        if cur_phase.phase_id != phase_id:
            target_idx = next(i for i, ph in enumerate(rt.phases) if ph.phase_id == phase_id)
            rt.pending_target_idx = target_idx
        rt.active_durations[phase_id] = green_duration_s
        return True, f"Scheduled {phase_id} green={green_duration_s:.1f}s at {junction_id}"

    def set_junction_failed(self, junction_id: str, failed: bool, traci_mod=None) -> None:
        rt = self._runtimes.get(junction_id)
        if rt is None:
            return
        if failed:
            rt.stage = "failed"
            rt.stage_elapsed_s = 0.0
            if traci_mod is not None:
                self._apply_sumo_all_red(traci_mod, rt, "failed")
        else:
            rt.stage = "green"
            rt.stage_elapsed_s = 0.0
            if traci_mod is not None:
                self._apply_sumo_green(traci_mod, rt, rt.current_idx)

    def step(self, dt_s: float, traci_mod=None) -> None:
        for rt in self._runtimes.values():
            if rt.stage == "failed":
                if traci_mod is not None:
                    self._apply_sumo_all_red(traci_mod, rt, "failed")
                continue

            rt.stage_elapsed_s += dt_s
            cur_phase = rt.phases[rt.current_idx]

            if rt.stage == "green":
                target_dur = rt.active_durations[cur_phase.phase_id]
                should_switch = rt.stage_elapsed_s >= target_dur or (
                    rt.pending_target_idx is not None and rt.stage_elapsed_s >= cur_phase.min_green_s
                )
                if should_switch and len(rt.phases) > 1:
                    rt.stage = "yellow"
                    rt.stage_elapsed_s = 0.0
                    if traci_mod is not None:
                        self._apply_sumo_yellow(traci_mod, rt)
                elif should_switch:
                    rt.stage_elapsed_s = 0.0
                elif traci_mod is not None:
                    self._apply_sumo_green(traci_mod, rt, rt.current_idx)

            elif rt.stage == "yellow":
                if rt.stage_elapsed_s >= cur_phase.yellow_s:
                    if cur_phase.all_red_s > 0.0:
                        rt.stage = "all_red"
                        rt.stage_elapsed_s = 0.0
                        if traci_mod is not None:
                            self._apply_sumo_all_red(traci_mod, rt, "all_red")
                    else:
                        self._advance_to_next_green(rt, traci_mod)

            elif rt.stage == "all_red":
                if rt.stage_elapsed_s >= cur_phase.all_red_s:
                    self._advance_to_next_green(rt, traci_mod)

    def _advance_to_next_green(self, rt: _JunctionSignalRuntime, traci_mod=None) -> None:
        if rt.pending_target_idx is not None:
            rt.current_idx = rt.pending_target_idx
            rt.pending_target_idx = None
        else:
            rt.current_idx = (rt.current_idx + 1) % len(rt.phases)
        rt.stage = "green"
        rt.stage_elapsed_s = 0.0
        if traci_mod is not None:
            self._apply_sumo_green(traci_mod, rt, rt.current_idx)

    def get_states(self, tls_sub_results: dict | None = None) -> tuple[list[JunctionState], list[SignalState]]:
        import traci.constants as tc

        j_states: list[JunctionState] = []
        s_states: list[SignalState] = []
        for jid, rt in self._runtimes.items():
            cur_phase = rt.phases[rt.current_idx]
            if rt.stage == "green":
                rem = max(0.0, rt.active_durations[cur_phase.phase_id] - rt.stage_elapsed_s)
            elif rt.stage == "yellow":
                rem = max(0.0, cur_phase.yellow_s - rt.stage_elapsed_s)
            elif rt.stage == "all_red":
                rem = max(0.0, cur_phase.all_red_s - rt.stage_elapsed_s)
            else:
                rem = 0.0

            phase_label = cur_phase.phase_id if rt.stage == "green" else f"{cur_phase.phase_id}:{rt.stage}"
            j_states.append(
                JunctionState(
                    junction_id=jid,
                    active_phase_id=phase_label,
                    phase_elapsed_s=round(rt.stage_elapsed_s, 2),
                    phase_remaining_s=round(rem, 2),
                )
            )
            state_str = "r"
            if tls_sub_results and jid in tls_sub_results:
                state_str = tls_sub_results[jid].get(tc.TL_RED_YELLOW_GREEN_STATE) or "r"
            elif rt.stage == "green":
                state_str = "G" * rt.n_links
            elif rt.stage == "yellow":
                state_str = "y" * rt.n_links
            else:
                state_str = "r" * rt.n_links

            s_states.append(
                SignalState(
                    junction_id=jid,
                    phase_id=phase_label,
                    state_string=state_str,
                )
            )
        return j_states, s_states
