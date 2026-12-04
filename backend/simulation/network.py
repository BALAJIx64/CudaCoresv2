"""Reproducible SUMO network inputs and route selection."""
from collections import deque
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

from backend.contracts.topology import EDGE_ENDPOINTS, JUNCTION_COORDINATES

ARM_OFFSETS = {"N": (0, 200), "S": (0, -200), "E": (200, 0), "W": (-200, 0)}


def route(origin, destination):
    """Find a connected non-U-turn route between the supplied edges."""
    if origin not in EDGE_ENDPOINTS or destination not in EDGE_ENDPOINTS:
        raise ValueError("unknown route edge")
    queue = deque([[origin]])
    while queue:
        path = queue.popleft()
        if path[-1] == destination:
            return path
        previous, junction = EDGE_ENDPOINTS[path[-1]]
        for edge, (start, end) in EDGE_ENDPOINTS.items():
            if start == junction and end != previous and edge not in path:
                queue.append(path + [edge])
    raise ValueError(f"no non-U-turn route from {origin} to {destination}")


def build_network(directory, netconvert):
    directory = Path(directory)
    nodes = ET.Element("nodes")
    positions = dict(JUNCTION_COORDINATES)
    for start, end in EDGE_ENDPOINTS.values():
        for node in (start, end):
            if node not in positions and "_" in node:
                junction, direction = node.split("_")
                x, y = JUNCTION_COORDINATES[junction]
                dx, dy = ARM_OFFSETS[direction]
                positions[node] = (x + dx, y + dy)
    for node, (x, y) in positions.items():
        ET.SubElement(nodes, "node", id=node, x=str(x), y=str(y),
                      type="traffic_light" if node in JUNCTION_COORDINATES else "priority")
    edges = ET.Element("edges")
    for edge, (start, end) in EDGE_ENDPOINTS.items():
        ET.SubElement(edges, "edge", id=edge, **{"from": start, "to": end}, numLanes="1", speed="13.89")
    connections = ET.Element("connections")
    for incoming, (previous, junction) in EDGE_ENDPOINTS.items():
        if junction not in JUNCTION_COORDINATES:
            continue
        for outgoing, (start, end) in EDGE_ENDPOINTS.items():
            if start == junction and end != previous:
                ET.SubElement(connections, "connection", **{"from": incoming, "to": outgoing}, fromLane="0", toLane="0")
    for name, tree in (("nodes.nod.xml", nodes), ("edges.edg.xml", edges), ("connections.con.xml", connections)):
        ET.ElementTree(tree).write(directory / name, encoding="utf-8", xml_declaration=True)
    output = directory / "network.net.xml"
    result = subprocess.run([str(netconvert), "--node-files", str(directory / "nodes.nod.xml"),
                    "--edge-files", str(directory / "edges.edg.xml"), "--connection-files",
                    str(directory / "connections.con.xml"), "--output-file", str(output),
                    "--no-turnarounds", "true", "--offset.disable-normalization", "true"],
                   check=True, capture_output=True, text=True)
    if result.stderr:
        print(result.stderr, file=sys.stderr, end="")
    return output
