"""Real simulator incident manager keeping IncidentGroundTruth separate from telemetry."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import uuid4

from shared.constants import IncidentStatus, IncidentType
from shared.contracts import IncidentGroundTruth, IncidentRequest, NetworkDefinition
from simulation.control.signal_controller import SafeSignalController
from simulation.traffic.demand_generator import DemandGenerator

ALL_SUMO_CLASSES = ["passenger", "bus", "truck", "authority", "emergency"]


@dataclass
class _ActiveIncidentRuntime:
    truth: IncidentGroundTruth
    expires_at_s: float | None
    stopped_vehicle_ids: list[str]
    blocked_lane_ids: list[str]
    failed_junction_ids: list[str]
    surge_road_ids: list[str]


class IncidentManager:
    """Applies, tracks, expires, and clears real SUMO traffic incidents."""

    def __init__(
        self,
        network: NetworkDefinition,
        signals: SafeSignalController,
        demand: DemandGenerator,
    ) -> None:
        self._network = network
        self._road_map = {r.road_id: r for r in network.roads}
        self._signals = signals
        self._demand = demand
        self._records: dict[str, IncidentGroundTruth] = {}
        self._runtimes: dict[str, _ActiveIncidentRuntime] = {}

    def create_incident(
        self,
        request: IncidentRequest,
        sim_time_s: float,
        traci_mod=None,
    ) -> IncidentGroundTruth:
        iid = f"inc_{uuid4().hex[:10]}"
        truth = IncidentGroundTruth(
            incident_id=iid,
            incident_type=request.incident_type,
            affected_road_ids=list(request.affected_road_ids),
            affected_lane_ids=list(request.affected_lane_ids),
            affected_junction_ids=list(request.affected_junction_ids),
            activated_at_s=sim_time_s,
            severity=request.severity,
            status=IncidentStatus.ACTIVE,
            cause_label=request.cause_label,
        )
        expires_at = sim_time_s + request.duration_s if request.duration_s is not None else None
        stopped_vehs: list[str] = []
        blocked_lanes: list[str] = []
        failed_juncs: list[str] = []
        surge_roads: list[str] = []

        # Extract optional explicit vehicle_id from cause_label ("vehicle_accident:<vid>" or "vehicle_breakdown:<vid>")
        target_vid: str | None = None
        if ":" in request.cause_label:
            prefix, maybe_vid = request.cause_label.split(":", 1)
            if prefix in ("vehicle_accident", "vehicle_breakdown") and maybe_vid:
                target_vid = maybe_vid.strip()

        if request.incident_type in (IncidentType.ACCIDENT, IncidentType.BREAKDOWN):
            if traci_mod is not None:
                active_ids = set(traci_mod.vehicle.getIDList())
                if target_vid and target_vid in active_ids:
                    vid = target_vid
                elif request.affected_road_ids:
                    on_road = list(traci_mod.edge.getLastStepVehicleIDs(request.affected_road_ids[0]))
                    vid = on_road[0] if on_road else None
                else:
                    vid = next(iter(active_ids), None)

                if vid:
                    try:
                        traci_mod.vehicle.setSpeed(vid, 0.0)
                        traci_mod.vehicle.setColor(vid, (255, 40, 40, 255))
                        stopped_vehs.append(vid)
                        lane_id = traci_mod.vehicle.getLaneID(vid)
                        if lane_id and not lane_id.startswith(":"):
                            traci_mod.lane.setDisallowed(lane_id, ALL_SUMO_CLASSES)
                            blocked_lanes.append(lane_id)
                            if lane_id not in truth.affected_lane_ids:
                                truth.affected_lane_ids.append(lane_id)
                    except Exception:
                        pass
            for lid in request.affected_lane_ids:
                if lid not in blocked_lanes and traci_mod is not None:
                    try:
                        traci_mod.lane.setDisallowed(lid, ALL_SUMO_CLASSES)
                        blocked_lanes.append(lid)
                    except Exception:
                        pass

        elif request.incident_type == IncidentType.LANE_OBSTRUCTION:
            lanes_to_block = list(request.affected_lane_ids)
            if not lanes_to_block and request.affected_road_ids:
                for rid in request.affected_road_ids:
                    road = self._road_map.get(rid)
                    if road and road.lanes:
                        lanes_to_block.append(road.lanes[0].lane_id)
            for lid in lanes_to_block:
                if traci_mod is not None:
                    try:
                        traci_mod.lane.setDisallowed(lid, ALL_SUMO_CLASSES)
                    except Exception:
                        pass
                blocked_lanes.append(lid)

        elif request.incident_type == IncidentType.ROAD_BLOCKAGE:
            for rid in request.affected_road_ids:
                road = self._road_map.get(rid)
                if not road:
                    continue
                for lane in road.lanes:
                    if traci_mod is not None:
                        try:
                            traci_mod.lane.setDisallowed(lane.lane_id, ALL_SUMO_CLASSES)
                        except Exception:
                            pass
                    blocked_lanes.append(lane.lane_id)

        elif request.incident_type in (IncidentType.SIGNAL_FAILURE, IncidentType.JUNCTION_FAILURE):
            for jid in request.affected_junction_ids:
                self._signals.set_junction_failed(jid, True, traci_mod)
                failed_juncs.append(jid)

        elif request.incident_type == IncidentType.DEMAND_SURGE:
            surge_roads = list(request.affected_road_ids) or list(self._network.entry_gateways[:2])
            self._demand.set_demand_surge(surge_roads, 2.5)

        self._records[iid] = truth
        self._runtimes[iid] = _ActiveIncidentRuntime(
            truth=truth,
            expires_at_s=expires_at,
            stopped_vehicle_ids=stopped_vehs,
            blocked_lane_ids=blocked_lanes,
            failed_junction_ids=failed_juncs,
            surge_road_ids=surge_roads,
        )

        # Remove un-departed vehicles queued on newly fully-blocked roads so SUMO never aborts on insertion.
        if traci_mod is not None and blocked_lanes:
            fully_blocked = self.get_blocked_road_ids()
            if fully_blocked and hasattr(traci_mod, "simulation") and hasattr(traci_mod.simulation, "getPendingVehicles"):
                try:
                    pending_ids = list(traci_mod.simulation.getPendingVehicles())
                except Exception:
                    pending_ids = []
                for pvid in pending_ids:
                    try:
                        route = traci_mod.vehicle.getRoute(pvid)
                        if route and route[0] in fully_blocked:
                            traci_mod.vehicle.remove(pvid)
                    except Exception:
                        pass

        return truth

    def step(self, sim_time_s: float, traci_mod=None) -> None:
        """Auto-expire timed incidents and keep stopped incident vehicles halted."""
        expired_ids = [
            iid
            for iid, rt in self._runtimes.items()
            if rt.expires_at_s is not None and sim_time_s >= rt.expires_at_s
        ]
        for iid in expired_ids:
            self.clear_incident(iid, sim_time_s, traci_mod)

        if traci_mod is not None:
            active_ids = set(traci_mod.vehicle.getIDList())
            for rt in self._runtimes.values():
                for vid in rt.stopped_vehicle_ids:
                    if vid in active_ids:
                        try:
                            traci_mod.vehicle.setSpeed(vid, 0.0)
                        except Exception:
                            pass

    def clear_incident(self, incident_id: str, sim_time_s: float, traci_mod=None) -> IncidentGroundTruth:
        if incident_id not in self._records:
            raise KeyError(f"Unknown incident_id: {incident_id}")
        rt = self._runtimes.pop(incident_id, None)
        if rt is not None:
            if traci_mod is not None:
                for lid in rt.blocked_lane_ids:
                    try:
                        traci_mod.lane.setDisallowed(lid, [])
                    except Exception:
                        pass
                active_ids = set(traci_mod.vehicle.getIDList())
                for vid in rt.stopped_vehicle_ids:
                    if vid in active_ids:
                        try:
                            traci_mod.vehicle.setSpeed(vid, -1.0)
                        except Exception:
                            pass
            for jid in rt.failed_junction_ids:
                self._signals.set_junction_failed(jid, False, traci_mod)
            if rt.surge_road_ids:
                self._demand.set_demand_surge(rt.surge_road_ids, 1.0)

        rec = self._records[incident_id]
        resolved = rec.model_copy(update={"status": IncidentStatus.RESOLVED, "resolved_at_s": sim_time_s})
        self._records[incident_id] = resolved
        return resolved

    def get_blocked_road_ids(self) -> set[str]:
        """Return roads where all lanes are currently blocked by active incidents."""
        blocked_lanes = {lid for rt in self._runtimes.values() for lid in rt.blocked_lane_ids}
        blocked_roads: set[str] = set()
        for road in self._network.roads:
            if all(l.lane_id in blocked_lanes for l in road.lanes):
                blocked_roads.add(road.road_id)
        return blocked_roads

    def get_blocked_lane_ids(self) -> set[str]:
        return {lid for rt in self._runtimes.values() for lid in rt.blocked_lane_ids}

    def get_stopped_vehicle_ids(self) -> set[str]:
        return {vid for rt in self._runtimes.values() for vid in rt.stopped_vehicle_ids}

    def list_active(self) -> list[IncidentGroundTruth]:
        return [rt.truth for rt in self._runtimes.values()]

    def reset(self) -> None:
        self._records.clear()
        self._runtimes.clear()
        self._demand.clear_demand_surges()
