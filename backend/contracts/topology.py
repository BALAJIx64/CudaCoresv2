"""The shared logical topology. SUMO owns lane and phase mappings."""

JUNCTION_COORDINATES = {"A": (0, 200), "B": (200, 200), "C": (0, 0), "D": (200, 0)}

_INTERNAL_LINKS = (("A", "B"), ("A", "C"), ("B", "D"), ("C", "D"))
_EXTERNAL_ARMS = {"A": ("N", "W"), "B": ("N", "E"), "C": ("S", "W"), "D": ("S", "E")}

EDGE_ENDPOINTS = {}
for left, right in _INTERNAL_LINKS:
    EDGE_ENDPOINTS[f"{left}_{right}"] = (left, right)
    EDGE_ENDPOINTS[f"{right}_{left}"] = (right, left)
for junction, directions in _EXTERNAL_ARMS.items():
    for direction in directions:
        arm = f"{junction}_{direction}"
        EDGE_ENDPOINTS[f"{arm}_{junction}"] = (arm, junction)
        EDGE_ENDPOINTS[f"{junction}_{arm}"] = (junction, arm)

MOVEMENT_JUNCTIONS = {
    f"{incoming_id}:{outgoing_id}": junction
    for incoming_id, (origin, junction) in EDGE_ENDPOINTS.items()
    for outgoing_id, (start, destination) in EDGE_ENDPOINTS.items()
    if junction in JUNCTION_COORDINATES and start == junction and origin != destination
}
