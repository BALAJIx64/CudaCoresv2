"""Fixture-compatible junction assessments and coordination."""

from uuid import uuid4

from backend.contracts import DecisionBatch, SimulationState


def forecast(queue, inflow, outflow, horizon_s=60):
    if queue is None or inflow is None or outflow is None:
        return None
    return max(0.0, queue + (inflow - outflow) * horizon_s / 60)


def decide(state: dict) -> dict:
    state = SimulationState.model_validate(state)
    if state.mode != "ai":
        return DecisionBatch(proposals=[], events=[]).model_dump(mode="json")
    active = any(item.junction_id == "B" and item.status == "active" for item in state.incidents)
    if not active:
        return DecisionBatch(proposals=[], events=[]).model_dump(mode="json")

    edges = {edge.edge_id: edge for edge in state.edges}
    messages = [("B", "Active incident at B; request upstream metering.")]
    for junction, edge_id in (("C", "A_C"), ("D", "B_D")):
        edge = edges.get(edge_id)
        if edge and edge.vehicle_count is not None and edge.storage_capacity_vehicles is not None:
            spare = max(0, edge.storage_capacity_vehicles - edge.vehicle_count)
            messages.append((junction, f"Edge {edge_id} has {spare} vehicles of spare storage."))
        else:
            messages.append((junction, f"Edge {edge_id} storage availability is unknown."))

    proposals = []
    for option in state.signal_options:
        if option.junction_id != "A" or not any(m.endswith(":A_B") for m in option.movement_ids):
            continue
        duration = max(option.min_green_s, option.current_green_s // 2)
        if duration >= option.current_green_s:
            continue
        edge = edges.get("A_B")
        predicted = None if edge is None else forecast(
            edge.queue_length, edge.incoming_flow_per_min, edge.outgoing_flow_per_min
        )
        detail = "unknown" if predicted is None else f"{predicted:.1f} vehicles"
        messages.append(("A", f"Proposes metering A_B; forecast queue is {detail}."))
        reason = "Reduce upstream inflow toward the active B incident."
        proposals.append({
            "decision_id": uuid4().hex,
            "command": {
                "command_id": uuid4().hex, "type": "set_green_duration",
                "junction_id": "A", "phase_id": option.phase_id,
                "duration_s": duration, "reason": reason,
            },
            "requires_approval": False, "reason": reason, "status": "proposed",
        })
    events = [
        {"agent_id": agent, "message": message, "simulation_time_s": state.simulation_time_s,
         "event_id": uuid4().hex}
        for agent, message in messages
    ]
    return DecisionBatch.model_validate({"proposals": proposals, "events": events}).model_dump(mode="json")
