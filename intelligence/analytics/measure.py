"""Telemetry-derived measurements. Only an explicit arrived state completes a trip."""
from collections import Counter
from statistics import mean
from shared.contracts import EmergencyMetrics, MetricsSnapshot


def average(values):
    values = list(values)
    return mean(values) if values else None


class Measurements:
    def __init__(self):
        self.first = {}
        self.completed = {}
        self.last_seen = {}
        self.wait = Counter()
        self.emergency = set()
        self.previous = None
        self.first_time = None
        self.report = {}
        self.waiting_ids = set()
        self.contract = None

    def observe(self, world, coordinator, counters=None):
        s = world.snapshot
        now = s.simulation_time_s
        if self.first_time is None:
            self.first_time = now
        dt = 0 if self.previous is None else now-self.previous
        self.previous = now
        active = [v for v in s.vehicles if v.state != "arrived"]
        present = {v.vehicle_id for v in s.vehicles}
        # Integrate observed stationary intervals while the vehicle remains visible.
        for vid in self.waiting_ids & present:
            self.wait[vid] += dt
        self.waiting_ids = {v.vehicle_id for v in active if v.speed_mps < .1}
        for v in s.vehicles:
            self.first.setdefault(v.vehicle_id, now)
            self.last_seen[v.vehicle_id] = now
            if v.vehicle_class in ("ambulance", "police"):
                self.emergency.add(v.vehicle_id)
            if v.state == "arrived":
                self.completed.setdefault(v.vehicle_id, now)
        elapsed = now-self.first_time
        counters = counters or {}
        total = counters.get("spawned_vehicles")
        completed = counters.get("completed_trips",len(self.completed))
        violations = counters.get("safety_violations")
        max_queue = max((r.queue for r in world.readings.values() if r.queue is not None),default=None)
        self.report = dict(run_id=s.run_id, simulation_time_s=now, sequence=s.sequence, is_mock=s.is_mock,
                           sampling_window_s=elapsed, active_vehicles=len(active), observed_vehicles=len(self.first),
                           spawned_vehicles=total, completed_trips=completed,
                           unfinished_or_unconfirmed=(total-completed if total is not None else len(self.first)-len(self.completed)),
                           avg_speed_mps=average(v.speed_mps for v in active),
                           avg_waiting_time_s=average(self.wait[v] for v in self.first),
                           avg_observed_trip_time_s=average(t-self.first[v] for v,t in self.completed.items()),
                           avg_observed_emergency_trip_s=average(t-self.first[v] for v,t in self.completed.items() if v in self.emergency),
                           throughput_veh_per_h=3600*completed/elapsed if elapsed else None,
                           max_queue_length_vehicles=max_queue,
                           congestion_score=average(r.congestion for r in world.readings.values() if r.congestion is not None),
                           applied_interventions=coordinator.applied,rejected_interventions=coordinator.rejected,
                           safety_violations=violations)
        emergency_trips = counters.get("completed_emergency_trips")
        self.contract = None
        if elapsed > 0 and None not in (total, emergency_trips, violations, max_queue):
            emergency = EmergencyMetrics(active_emergency_vehicles=sum(v.vehicle_id in self.emergency for v in active),
                                         completed_emergency_trips=emergency_trips)
            self.contract = MetricsSnapshot(**{k:self.report[k] for k in MetricsSnapshot.model_fields
                                               if k != "emergency_vehicle_metrics"}, emergency_vehicle_metrics=emergency)
        return self.report
