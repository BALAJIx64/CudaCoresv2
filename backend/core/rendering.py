"""Prepare renderer data without inventing geometry or vehicle dynamics."""

from backend.contracts import SimulationState


def prepare_renderer_snapshot(state: dict, network_id: str):
    if not network_id:
        raise ValueError("A network identity is required")
    value = SimulationState.model_validate(state)
    return {
        "network_id": network_id,
        "run_id": value.run_id,
        "simulation_time_s": value.simulation_time_s,
        "coordinate_system": "SUMO metres, y up",
        "junctions": [item.model_dump(mode="json") for item in value.junctions],
        "vehicles": [
            {**item.model_dump(mode="json"), "heading": None, "dimensions": None, "vehicle_class": None}
            for item in value.vehicles
        ],
        "incidents": [item.model_dump(mode="json") for item in value.incidents],
        "road_geometry": None,
        "lane_geometry": None,
        "signal_geometry": None,
    }
