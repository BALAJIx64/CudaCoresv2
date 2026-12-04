"""Matched experiments through the same single-owner runtime as the live application."""
import json
from statistics import mean
from uuid import uuid4

import numpy as np
from pydantic import Field, model_validator
from shared.contracts import IncidentRequest
from shared.contracts.network import StrictModel
from simulation.interface import SimulationConfig


class ScheduledIncident(StrictModel):
    at_step: int = Field(ge=0)
    request: IncidentRequest


class Experiment(StrictModel):
    seeds: list[int] = Field(min_length=1, max_length=32)
    warmup_steps: int = Field(ge=0)
    measurement_steps: int = Field(ge=1)
    incidents: list[ScheduledIncident] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_schedule(self):
        if len(self.seeds) != len(set(self.seeds)) or min(self.seeds)<0:
            raise ValueError("Seeds must be unique nonnegative integers")
        if any(i.at_step >= self.warmup_steps+self.measurement_steps for i in self.incidents):
            raise ValueError("Incident lies outside experiment")
        return self


def distribution(samples):
    if not samples:
        return None
    return dict(count=len(samples),mean=float(np.mean(samples)),median=float(np.median(samples)),
                p90=float(np.percentile(samples,90)))


def compare(factory, config: SimulationConfig, experiment: Experiment, journal=None):
    """factory returns a fresh Runtime. The engine must reproduce exogenous demand from the seed."""
    pairs = []
    for seed in experiment.seeds:
        pair = {"seed":seed}
        initial = None
        demand = None
        for mode in ("MANUAL","AI_INJECTOR"):
            rt = factory()
            try:
                # Both arms start in MANUAL, including the warm-up period.
                cfg = SimulationConfig.model_validate(config.model_dump() | dict(
                    run_id=uuid4().hex,seed=seed,initial_mode="MANUAL"))
                rt.start(cfg)
                def incident(step):
                    for item in experiment.incidents:
                        if item.at_step == step:
                            rt.incident(item.request)
                for step in range(experiment.warmup_steps):
                    incident(step)
                    rt.step()
                s = rt.world.snapshot
                fingerprint = s.model_dump_json(exclude={"run_id"})
                if initial is None:
                    initial = fingerprint
                elif fingerprint != initial:
                    raise ValueError("Matched arms have different measurement-window initial states")
                if mode == "AI_INJECTOR":
                    from shared.constants import ManagementMode
                    rt.mode(ManagementMode.AI_INJECTOR)
                start = s.simulation_time_s
                initial_done = set(rt.measure.completed)
                initial_completed_count = rt.measure.report["completed_trips"]
                initial_active = {v.vehicle_id for v in s.vehicles if v.state != "arrived"}
                initial_wait = rt.measure.wait.copy()
                queue, congestion, secondary = [], [], []
                affected = {r for item in experiment.incidents for r in item.request.affected_road_ids}
                incidents = []
                arrivals = {}
                for step in range(experiment.measurement_steps):
                    absolute = step+experiment.warmup_steps
                    for item in experiment.incidents:
                        if item.at_step == absolute:
                            incidents.append((rt.world.snapshot.simulation_time_s,item.request.affected_road_ids))
                    incident(absolute)
                    rt.step()
                    for vehicle in rt.world.snapshot.vehicles:
                        arrivals.setdefault(vehicle.vehicle_id, (
                            rt.measure.first[vehicle.vehicle_id],vehicle.vehicle_class.value,vehicle.destination_road_id))
                    report = rt.measure.report
                    if report["max_queue_length_vehicles"] is not None:
                        queue.append(report["max_queue_length_vehicles"])
                    if report["congestion_score"] is not None:
                        congestion.append(report["congestion_score"])
                    other = [v.queue for r,v in rt.world.readings.items() if r not in affected and v.queue is not None]
                    if other and affected:
                        secondary.append(max(other))
                end = rt.world.snapshot.simulation_time_s
                if end <= start:
                    raise ValueError("Simulator did not advance")
                completed = {v:t for v,t in rt.measure.completed.items() if v not in initial_done}
                total_completed = rt.measure.report["completed_trips"] - initial_completed_count
                cohort = (initial_active | set(arrivals)) - initial_done
                durations = [t-rt.measure.first[v] for v,t in completed.items()]
                exposure = [max(0,completed.get(v,rt.measure.last_seen[v])-max(start,rt.measure.first[v])) for v in cohort]
                episodes = [h for a in rt.control.agents.values() for m in a.approaches.values()
                            for h in [*m.recoveries,m.hypothesis] if h]
                matches = []
                for onset, roads in incidents:
                    match = next((h for h in sorted(episodes,key=lambda h:h["detected_at_s"])
                                  if h["road_id"] in roads and h["onset_s"]>=onset), None)
                    if match:
                        episodes.remove(match)
                    matches.append(dict(onset_s=onset, roads=roads, detection_latency_s=match["detected_at_s"]-onset if match else None,
                                        recovery_from_onset_s=match["recovered_at_s"]-onset if match and "recovered_at_s" in match else None))
                pair[mode] = dict(is_mock=s.is_mock,window_s=end-start,completed=total_completed,
                                  unfinished=rt.measure.report["unfinished_or_unconfirmed"],cohort=len(cohort),travel_s=distribution(durations),
                                  observed_time_in_window_s=distribution(exposure),
                                  waiting_s=distribution([rt.measure.wait[v]-initial_wait[v] for v in cohort]),
                                  emergency_travel_s=distribution([t-rt.measure.first[v] for v,t in completed.items() if v in rt.measure.emergency]),
                                  throughput_veh_h=3600*total_completed/(end-start),
                                  mean_max_queue=mean(queue) if queue else None,
                                  mean_congestion=mean(congestion) if congestion else None,
                                  secondary_max_queue_vehicles=mean(secondary) if secondary else None,
                                  applied=rt.control.applied,rejected=rt.control.rejected,
                                  safety_violations=rt.measure.report["safety_violations"],incidents=matches)
                if demand is None:
                    demand = arrivals
                else:
                    pair["observed_demand_matched"] = arrivals == demand
                    pair["comparison_status"] = "matched observed demand" if arrivals == demand else "unmatched demand"
            finally:
                try:
                    if rt.state in ("running","paused","faulted"):
                        rt.lifecycle("stop")
                finally:
                    rt.journal.close()
        pairs.append(pair)
    result = dict(network_id=config.network.network_id, step_duration_s=config.step_duration_s,
                  protocol=experiment.model_dump(mode="json"),pairs=pairs,is_mock=pairs[0]["MANUAL"]["is_mock"])
    if journal:
        with journal.transaction():
            journal.db.execute("INSERT INTO comparisons(body) VALUES (?)",(json.dumps(result),))
    return result
