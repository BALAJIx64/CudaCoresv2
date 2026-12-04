"""Prepare renderer data without inventing geometry or vehicle dynamics."""

from backend.contracts import SimulationState


def prepare_renderer_snapshot(state: dict, network_id: str, telemetry: dict | None = None):
    if not network_id:
        raise ValueError("A network identity is required")
    value = SimulationState.model_validate(state)
    details = (telemetry or {}).get("vehicle_details") or {}
    vehicles = []
    for item in value.vehicles:
        info = details.get(item.vehicle_id) or {}
        length_m = info.get("length_m")
        width_m = info.get("width_m")
        dimensions = {"length_m": length_m, "width_m": width_m} if length_m is not None and width_m is not None else None
        vehicles.append({
            **item.model_dump(mode="json"),
            "heading": info.get("heading_deg"),
            "dimensions": dimensions,
            "vehicle_class": info.get("vehicle_class"),
        })
    return {
        "network_id": network_id,
        "run_id": value.run_id,
        "simulation_time_s": value.simulation_time_s,
        "coordinate_system": "SUMO metres, y up",
        "junctions": [item.model_dump(mode="json") for item in value.junctions],
        "vehicles": vehicles,
        "incidents": [item.model_dump(mode="json") for item in value.incidents],
        "road_geometry": None,
        "lane_geometry": None,
        "signal_geometry": None,
    }
