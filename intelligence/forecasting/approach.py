"""Local queue extrapolation and persistent, observable slowdown hypotheses."""
from collections import deque
from dataclasses import asdict, dataclass
from statistics import mean
import numpy as np


@dataclass(frozen=True)
class Forecast:
    made_at_s: float
    horizon_s: float
    queue_vehicles: float
    growth_veh_s: float
    predicted_storage_ratio: float
    travel_time_s: float | None
    estimated_arrival_veh_h: float | None
    residual_error_vehicles: float
    samples: int


class Approach:
    horizon = 10.0

    def __init__(self):
        self.samples = deque(maxlen=12)
        self.pending = deque()
        self.errors = deque(maxlen=120)
        self.slow_since = None
        self.hypothesis = None
        self.recoveries = deque(maxlen=16)
        self.forecast = None
        self.last_time = None
        self.lifecycle_stage = "normal"

    def observe(self, time, reading, road, discharge_expected=True, active_intervention=False):
        if self.last_time is not None and time <= self.last_time:
            return
        gap = self.last_time is not None and time-self.last_time > self.horizon
        self.last_time = time
        if gap or reading is None or reading.queue is None:
            self.samples.clear()
            self.pending.clear()
            self.forecast = self.slow_since = self.hypothesis = None
            self.lifecycle_stage = "normal"
        if reading is None or reading.queue is None:
            return
        while self.pending and self.pending[0].made_at_s + self.horizon <= time:
            prior = self.pending.popleft()
            if time-prior.made_at_s-self.horizon <= 1:
                self.errors.append(abs(reading.queue-prior.queue_vehicles))
        self.samples.append((time, reading.queue))
        times, queues = np.array(self.samples, dtype=float).T
        times -= times[-1]
        slope = 0.0
        error = 0.0
        if len(times) >= 2:
            slope, intercept = np.polyfit(times, queues, 1)
            error = float(np.sqrt(np.mean((queues-(slope*times+intercept))**2)))
        estimate = max(0.0, reading.queue + float(slope)*self.horizon)
        ratio = min(1.0, estimate/road.capacity_vehicles)
        arrivals = None if reading.flow is None else max(0.0, reading.flow + 3600*slope)
        # Queue-delay projection assumes the measured discharge rate lasts for the horizon.
        travel = reading.cost
        if travel is not None and reading.flow:
            travel = max(road.length_m/road.speed_limit_mps, travel + (estimate-reading.queue)*3600/reading.flow)
        self.forecast = Forecast(time, self.horizon, estimate, float(slope), ratio, travel,
                                 arrivals, error, len(times))
        self.pending.append(self.forecast)
        slow = reading.congestion is not None and reading.congestion >= .8
        occupied = reading.occupancy is not None and reading.occupancy >= .6
        low_discharge = reading.flow is not None and reading.flow < 180*road.lane_count
        if discharge_expected and slow and occupied and low_discharge and reading.queue > 0:
            if self.slow_since is None:
                self.slow_since = time
            duration = time-self.slow_since
            if duration >= 6:
                self.hypothesis = dict(kind="persistent abnormal slowdown", road_id=road.road_id,
                                       detected_at_s=self.hypothesis["detected_at_s"] if self.hypothesis else time,
                                       onset_s=self.slow_since, severity_ratio=reading.occupancy,
                                       evidence_score=min(1., .6 + duration/60), speed_mps=reading.speed,
                                       occupancy_ratio=reading.occupancy, flow_veh_h=reading.flow)
                self.lifecycle_stage = "active_intervention" if active_intervention else "persistent_disruption"
            else:
                self.lifecycle_stage = "emerging_abnormality"
        elif discharge_expected:
            if self.hypothesis and None not in (reading.speed, reading.occupancy, reading.flow):
                self.recoveries.append(dict(**self.hypothesis, recovered_at_s=time))
                self.lifecycle_stage = "recovery"
            else:
                self.lifecycle_stage = "normal"
            self.slow_since = self.hypothesis = None
        elif self.hypothesis is None:
            self.slow_since = None
            self.lifecycle_stage = "normal"
        elif active_intervention:
            self.lifecycle_stage = "active_intervention"

    def report(self):
        return dict(forecast=asdict(self.forecast) if self.forecast else None,
                    queue_mae_vehicles=mean(self.errors) if self.errors else None,
                    matched_predictions=len(self.errors), hypothesis=self.hypothesis,
                    lifecycle_stage=self.lifecycle_stage,
                    recoveries=list(self.recoveries))
