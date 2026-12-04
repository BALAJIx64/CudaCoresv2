"""Internal metadata for future calibrated networks, separate from v1 API schemas."""

from dataclasses import dataclass
from typing import Literal

from backend.contracts import PerceptionOutput


@dataclass(frozen=True)
class CameraAssociation:
    camera_id: str
    video_path: str
    junction_id: str
    calibration_reference: str | None
    # Each entry is an explicitly configured counting line and network edge.
    line_edges: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class NetworkContext:
    network_id: str
    source: Literal["manual", "osm"]
    junction_ids: tuple[str, ...]
    edge_ids: tuple[str, ...]
    cameras: tuple[CameraAssociation, ...] = ()

    def validate(self):
        if not self.network_id or not self.junction_ids or len(set(self.junction_ids)) != len(self.junction_ids):
            raise ValueError("Network identity and unique junctions are required")
        if self.source not in ("manual", "osm") or len(set(self.edge_ids)) != len(self.edge_ids):
            raise ValueError("Invalid network source or duplicate edges")
        if len({camera.camera_id for camera in self.cameras}) != len(self.cameras):
            raise ValueError("Camera IDs must be unique")
        for camera in self.cameras:
            if not camera.camera_id or not camera.video_path or camera.junction_id not in self.junction_ids:
                raise ValueError("Camera association must identify an existing junction and video")
            if len({line for line, _ in camera.line_edges}) != len(camera.line_edges):
                raise ValueError("Counting line IDs must be unique per camera")
            if any(not line or edge not in self.edge_ids for line, edge in camera.line_edges):
                raise ValueError("Counting lines must map to edges in this network")


def agent_roster(context: NetworkContext):
    context.validate()
    return tuple(context.junction_ids)


def prepare_observation_mapping(context: NetworkContext, camera_id: str, payload: dict,
                                observation_index: int, *, confirmed: bool):
    """Return confirmed, explicitly mapped observations; no scenario is changed."""
    context.validate()
    if confirmed is not True:
        raise ValueError("Explicit human confirmation is required")
    camera = next((item for item in context.cameras if item.camera_id == camera_id), None)
    if camera is None or not camera.calibration_reference:
        raise ValueError("A configured, calibrated camera is required")
    output = PerceptionOutput.model_validate(payload)
    if output.junction_id != camera.junction_id:
        raise ValueError("Observation junction does not match the camera association")
    if observation_index < 0 or observation_index >= len(output.observations):
        raise ValueError("Observation index is unavailable")
    observation = output.observations[observation_index]
    allowed_edges = {edge for _, edge in camera.line_edges}
    if any(flow.edge_id not in allowed_edges for flow in observation.directional_flows):
        raise ValueError("Observed directional flow has no configured counting-line mapping")
    return {
        "network_id": context.network_id,
        "camera_id": camera.camera_id,
        "video_path": camera.video_path,
        "calibration_reference": camera.calibration_reference,
        "observation_timestamp_s": observation.timestamp_s,
        "directional_flows": [flow.model_dump(mode="json") for flow in observation.directional_flows],
        "incoming_vehicles_per_min": observation.incoming_vehicles_per_min,
        "outgoing_vehicles_per_min": observation.outgoing_vehicles_per_min,
        "incident_suspected": observation.incident_suspected,
        "incident_confirmed": False,
        "operator_confirmed_mapping": True,
    }
