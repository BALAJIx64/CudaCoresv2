"""Topology-driven junction assessments and coordinated signal proposals."""

import json
from dataclasses import dataclass
from uuid import uuid4

from backend.contracts import DecisionBatch, SimulationState
from backend.contracts.topology import EDGE_ENDPOINTS, JUNCTION_COORDINATES


@dataclass(frozen=True)
class Policy:
    horizon_s: int = 60
    max_upstream_occupancy: float = 0.85
    max_forecast_occupancy: float = 0.9
    approval_upstream_occupancy: float = 0.6
    max_reduction_fraction: float = 0.25
    min_green_fraction: float = 0.5


DEFAULT_POLICY = Policy()


def forecast(queue, inflow, outflow, horizon_s=60):
    if queue is None or inflow is None or outflow is None:
        return None
    return max(0.0, queue + (inflow - outflow) * horizon_s / 60)


def assess_phase(state, option, policy=DEFAULT_POLICY):
    """Assess every movement sharing a phase against observed edge storage."""
    edges = {edge.edge_id: edge for edge in state.edges}
    active = {incident.junction_id for incident in state.incidents if incident.status == 'active'}
    affected = []
    incoming = set()
    outgoing = set()
    for movement in option.movement_ids:
        source, target = movement.split(':', 1)
        incoming.add(source)
        outgoing.add(target)
        origin, destination = EDGE_ENDPOINTS[target]
        if origin == option.junction_id and destination in active:
            affected.append(target)
    if not affected:
        return None, 'No movement feeds an active incident junction'
    risks = []
    affected_junctions = {EDGE_ENDPOINTS[edge][1] for edge in affected}
    incident_edges = {incident.edge_id for incident in state.incidents
                      if incident.status == 'active' and incident.junction_id in affected_junctions}
    for edge_id in incoming | outgoing | incident_edges:
        edge = edges.get(edge_id)
        if (edge is None or edge.storage_capacity_vehicles in (None, 0)
                or edge.vehicle_count is None or edge.queue_length is None):
            return None, f'Missing queue or storage measurements for {edge_id}'
        predicted = forecast(edge.queue_length, edge.incoming_flow_per_min,
                             edge.outgoing_flow_per_min, policy.horizon_s)
        if predicted is None:
            return None, f'Missing flow measurements for {edge_id}'
        occupancy = edge.vehicle_count / edge.storage_capacity_vehicles
        projected = predicted / edge.storage_capacity_vehicles
        if occupancy > 1:
            return None, f'Storage is exceeded on {edge_id}'
        if edge_id in incoming and (occupancy >= policy.max_upstream_occupancy
                                    or projected >= policy.max_forecast_occupancy):
            return None, f'Spillback risk on upstream edge {edge_id}'
        risks.append((edge_id, occupancy, projected))
    upstream_risk = max((max(occ, predicted) for edge, occ, predicted in risks if edge in incoming), default=0)
    return {'affected': sorted(set(affected)), 'risk': upstream_risk, 'measurements': risks}, None


def decide(state: dict, policy=DEFAULT_POLICY) -> dict:
    state = SimulationState.model_validate(state)
    if state.mode != 'ai':
        return DecisionBatch(proposals=[], events=[]).model_dump(mode='json')
    active = [item for item in state.incidents if item.status == 'active']
    if not active:
        return DecisionBatch(proposals=[], events=[]).model_dump(mode='json')
    events = []
    edges = {edge.edge_id: edge for edge in state.edges}

    def emit(agent, kind, **details):
        events.append({'agent_id': agent, 'message': json.dumps({'kind': kind, **details}, sort_keys=True),
                       'simulation_time_s': state.simulation_time_s, 'event_id': uuid4().hex})

    for junction in JUNCTION_COORDINATES:
        local_edges = [edge for edge in state.edges if edge.to_node == junction]
        known = [edge.queue_length for edge in local_edges if edge.queue_length is not None]
        emit(junction, 'local_assessment', incoming_edges=len(local_edges),
             known_queues=len(known), queue_sum=sum(known) if known else None)
    for incident in active:
        neighbors = sorted({source for source, destination in EDGE_ENDPOINTS.values()
                            if destination == incident.junction_id and source in JUNCTION_COORDINATES})
        emit(incident.junction_id, 'upstream_request', incident_id=incident.incident_id,
             edge_id=incident.edge_id, upstream_junctions=neighbors)
        alternatives = []
        for edge in state.edges:
            if edge.from_node == incident.junction_id and edge.edge_id != incident.edge_id:
                available = None
                if edge.storage_capacity_vehicles is not None and edge.vehicle_count is not None:
                    available = max(0, edge.storage_capacity_vehicles - edge.vehicle_count)
                alternatives.append({'edge_id': edge.edge_id, 'available_storage': available})
        emit(incident.junction_id, 'downstream_assessment', alternatives=alternatives)
    candidates = []
    for option in state.signal_options:
        assessment, reason = assess_phase(state, option, policy)
        if assessment is None:
            continue
        minimum = max(option.min_green_s, round(option.current_green_s * policy.min_green_fraction))
        reduction = max(1, int(option.current_green_s * policy.max_reduction_fraction))
        duration = max(minimum, option.current_green_s - reduction)
        if duration >= option.current_green_s:
            continue
        affected = assessment['affected']
        affected_junctions = {EDGE_ENDPOINTS[edge][1] for edge in affected}
        downstream = [item.edge_id for item in active if item.junction_id in affected_junctions]
        target_pressure = max(
            max(edges[e].queue_length, edges[e].vehicle_count,
                forecast(edges[e].queue_length, edges[e].incoming_flow_per_min,
                         edges[e].outgoing_flow_per_min, policy.horizon_s))
            / edges[e].storage_capacity_vehicles
            for e in affected + downstream
        )
        score = target_pressure - assessment['risk']
        if score < 0:
            continue
        reason = (f"Meter {', '.join(affected)}; target queue pressure {target_pressure:.2f}; "
                  f"maximum upstream occupancy/forecast {assessment['risk']:.2f}; score {score:.2f}.")
        candidates.append((score, option, duration, assessment, reason))
    candidates.sort(key=lambda item: (-item[0], item[1].junction_id, item[1].phase_id))
    proposals = []
    if candidates:
        score, option, duration, assessment, reason = candidates[0]
        emit(option.junction_id, 'candidate_selected', phase_id=option.phase_id,
             affected_edges=assessment['affected'], upstream_risk=assessment['risk'],
             score=score, alternatives_considered=len(candidates))
        proposals.append({'decision_id': uuid4().hex,
                          'command': {'command_id': uuid4().hex, 'type': 'set_green_duration',
                                      'junction_id': option.junction_id, 'phase_id': option.phase_id,
                                      'duration_s': duration, 'reason': reason},
                          'requires_approval': assessment['risk'] >= policy.approval_upstream_occupancy,
                          'reason': reason, 'status': 'proposed'})
    return DecisionBatch.model_validate({'proposals': proposals, 'events': events}).model_dump(mode='json')
