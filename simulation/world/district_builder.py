"""Authoritative 1.5km x 1.5km irregular urban district builder (8 managed junctions, 6 passive intersections, LHT)."""

from __future__ import annotations

import json
import math
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import sumolib

from shared.constants import JunctionType, VehicleClass
from shared.contracts import (
    JunctionDef,
    LaneDef,
    NetworkDefinition,
    PhaseTransitionDef,
    Point3D,
    RoadSegmentDef,
    SignalGroupDef,
    SignalPhaseDef,
    SignalPlan,
    SignalPlanEntry,
    TurnDef,
)

SUMO_HOME = os.environ.get("SUMO_HOME", r"C:\Program Files\SUMO")
NETCONVERT_EXE = str(Path(SUMO_HOME) / "bin" / "netconvert.exe")

ALL_CLASSES = [
    VehicleClass.CAR,
    VehicleClass.BUS,
    VehicleClass.LORRY,
    VehicleClass.POLICE,
    VehicleClass.AMBULANCE,
]
NO_LORRY_CLASSES = [
    VehicleClass.CAR,
    VehicleClass.BUS,
    VehicleClass.POLICE,
    VehicleClass.AMBULANCE,
]
LOCAL_LIGHT_CLASSES = [
    VehicleClass.CAR,
    VehicleClass.POLICE,
    VehicleClass.AMBULANCE,
]

SUMO_VCLASS_MAP: dict[VehicleClass, str] = {
    VehicleClass.CAR: "passenger",
    VehicleClass.BUS: "bus",
    VehicleClass.LORRY: "truck",
    VehicleClass.POLICE: "authority",
    VehicleClass.AMBULANCE: "emergency",
}


@dataclass(frozen=True)
class NodeSpec:
    junction_id: str
    name: str
    x: float
    y: float
    junction_type: JunctionType
    is_managed: bool
    has_signal: bool


@dataclass(frozen=True)
class EdgeSpec:
    road_id: str
    from_id: str
    to_id: str
    num_lanes: int
    speed_mps: float
    is_one_way: bool
    allowed_classes: tuple[VehicleClass, ...]
    shape: tuple[tuple[float, float], ...] | None = None
    zone: str = "arterial"


def _arc_points(
    p0: tuple[float, float],
    p1: tuple[float, float],
    offset_m: float,
    segments: int = 5,
) -> tuple[tuple[float, float], ...]:
    """Generate a smooth curved polyline between p0 and p1 with perpendicular offset."""
    mx = (p0[0] + p1[0]) * 0.5
    my = (p0[1] + p1[1]) * 0.5
    dx = p1[0] - p0[0]
    dy = p1[1] - p0[1]
    length = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / length, dx / length
    cx, cy = mx + nx * offset_m, my + ny * offset_m
    pts: list[tuple[float, float]] = []
    for i in range(segments + 1):
        t = i / segments
        u = 1.0 - t
        x = u * u * p0[0] + 2 * u * t * cx + t * t * p1[0]
        y = u * u * p0[1] + 2 * u * t * cy + t * t * p1[1]
        pts.append((round(x, 2), round(y, 2)))
    return tuple(pts)


def get_district_specs() -> tuple[list[NodeSpec], list[EdgeSpec], list[str], list[str]]:
    """Return 8 managed junctions, 6 passive intersections (incl. 4-node roundabout), 8 gateways, and roads."""
    nodes: list[NodeSpec] = [
        # 8 Managed Signalized Junctions
        NodeSpec("J_M1", "Central Commercial Plaza", 0.0, 0.0, JunctionType.FOUR_WAY, True, True),
        NodeSpec("J_M2", "West Police & Civic Cross", -360.0, 40.0, JunctionType.FOUR_WAY, True, True),
        NodeSpec("J_M3", "North-West Residential Gate", -280.0, 420.0, JunctionType.T_JUNCTION, True, True),
        NodeSpec("J_M4", "North-East Hospital Junction", 320.0, 380.0, JunctionType.FOUR_WAY, True, True),
        NodeSpec("J_M5", "East Market Loop Junction", 410.0, -20.0, JunctionType.FOUR_WAY, True, True),
        NodeSpec("J_M6", "South-East Industrial Freight Hub", 360.0, -410.0, JunctionType.T_JUNCTION, True, True),
        NodeSpec("J_M7", "South Bypass Interchange", -40.0, -430.0, JunctionType.IRREGULAR, True, True),
        NodeSpec("J_M8", "South-West Parkside Junction", -410.0, -350.0, JunctionType.T_JUNCTION, True, True),
        # 6 Passive Intersections (4-node Clockwise LHT Roundabout + 2 Unsignalized T-junctions)
        NodeSpec("J_P1", "Central Park Roundabout South", -60.0, 175.0, JunctionType.ROUNDABOUT, False, False),
        NodeSpec("J_P2", "Central Park Roundabout West", -125.0, 240.0, JunctionType.ROUNDABOUT, False, False),
        NodeSpec("J_P3", "Central Park Roundabout North", -60.0, 305.0, JunctionType.ROUNDABOUT, False, False),
        NodeSpec("J_P4", "Central Park Roundabout East", 5.0, 240.0, JunctionType.ROUNDABOUT, False, False),
        NodeSpec("J_P5", "Parkside Residential Unsignalized T", -320.0, 210.0, JunctionType.T_JUNCTION, False, False),
        NodeSpec("J_P6", "Market-Industrial Connector", 470.0, -210.0, JunctionType.T_JUNCTION, False, False),
        # 8 Boundary Entry/Exit Gateways
        NodeSpec("J_G1", "West Civic Gateway", -720.0, 60.0, JunctionType.GATEWAY, False, False),
        NodeSpec("J_G2", "North-West Gateway", -320.0, 720.0, JunctionType.GATEWAY, False, False),
        NodeSpec("J_G3", "North-East Hospital Gateway", 350.0, 720.0, JunctionType.GATEWAY, False, False),
        NodeSpec("J_G4", "East Commercial Gateway", 720.0, -40.0, JunctionType.GATEWAY, False, False),
        NodeSpec("J_G5", "East-South Industrial Gateway", 720.0, -230.0, JunctionType.GATEWAY, False, False),
        NodeSpec("J_G6", "South-East Freight Gateway", 420.0, -720.0, JunctionType.GATEWAY, False, False),
        NodeSpec("J_G7", "South Bypass Gateway", -50.0, -720.0, JunctionType.GATEWAY, False, False),
        NodeSpec("J_G8", "South-West Gateway", -700.0, -380.0, JunctionType.GATEWAY, False, False),
    ]
    pos = {n.junction_id: (n.x, n.y) for n in nodes}

    edges: list[EdgeSpec] = []
    entry_gateways: list[str] = []
    exit_gateways: list[str] = []

    def add_two_way(
        rid_fwd: str,
        rid_rev: str,
        u: str,
        v: str,
        lanes: int,
        speed: float,
        classes: tuple[VehicleClass, ...] = tuple(ALL_CLASSES),
        curve_offset: float = 0.0,
        zone: str = "arterial",
        is_gateway: bool = False,
    ) -> None:
        shape_fwd = _arc_points(pos[u], pos[v], curve_offset) if abs(curve_offset) > 0.1 else None
        shape_rev = tuple(reversed(shape_fwd)) if shape_fwd is not None else None
        edges.append(EdgeSpec(rid_fwd, u, v, lanes, speed, False, classes, shape_fwd, zone))
        edges.append(EdgeSpec(rid_rev, v, u, lanes, speed, False, classes, shape_rev, zone))
        if is_gateway:
            entry_gateways.append(rid_fwd)
            exit_gateways.append(rid_rev)

    # 8 Two-way Gateways (16 directed roads)
    add_two_way("R_G1_IN", "R_G1_OUT", "J_G1", "J_M2", 2, 16.67, zone="civic", is_gateway=True)
    add_two_way("R_G2_IN", "R_G2_OUT", "J_G2", "J_M3", 2, 13.89, zone="residential", is_gateway=True)
    add_two_way("R_G3_IN", "R_G3_OUT", "J_G3", "J_M4", 2, 13.89, tuple(NO_LORRY_CLASSES), zone="hospital", is_gateway=True)
    add_two_way("R_G4_IN", "R_G4_OUT", "J_G4", "J_M5", 2, 13.89, zone="commercial", is_gateway=True)
    add_two_way("R_G5_IN", "R_G5_OUT", "J_G5", "J_P6", 2, 16.67, zone="industrial", is_gateway=True)
    add_two_way("R_G6_IN", "R_G6_OUT", "J_G6", "J_M6", 2, 16.67, zone="industrial", is_gateway=True)
    add_two_way("R_G7_IN", "R_G7_OUT", "J_G7", "J_M7", 2, 16.67, zone="bypass", is_gateway=True)
    add_two_way("R_G8_IN", "R_G8_OUT", "J_G8", "J_M8", 2, 13.89, zone="residential", is_gateway=True)

    # Central E-W Arterial (3 lanes per direction)
    add_two_way("R_M2_M1", "R_M1_M2", "J_M2", "J_M1", 3, 13.89, curve_offset=18.0, zone="commercial")
    add_two_way("R_M1_M5", "R_M5_M1", "J_M1", "J_M5", 3, 13.89, curve_offset=-14.0, zone="commercial")

    # Central N-S Arterial
    add_two_way("R_M1_P1", "R_P1_M1", "J_M1", "J_P1", 2, 13.89, curve_offset=-22.0, zone="park")
    add_two_way("R_M1_M7", "R_M7_M1", "J_M1", "J_M7", 2, 13.89, curve_offset=20.0, zone="commercial")

    # Clockwise Roundabout Ring (Left-Hand Traffic: 4 one-way curved segments around (-60, 240), r=65m)
    rc = (-60.0, 240.0)
    r_rad = 65.0

    def _rb_arc(a0_deg: float, a1_deg: float) -> tuple[tuple[float, float], ...]:
        pts = []
        for i in range(7):
            ang = math.radians(a0_deg + (a1_deg - a0_deg) * (i / 6.0))
            pts.append((round(rc[0] + r_rad * math.cos(ang), 2), round(rc[1] + r_rad * math.sin(ang), 2)))
        return tuple(pts)

    edges.append(EdgeSpec("R_RB_S_W", "J_P1", "J_P2", 2, 11.11, True, tuple(ALL_CLASSES), _rb_arc(270, 180), "park"))
    edges.append(EdgeSpec("R_RB_W_N", "J_P2", "J_P3", 2, 11.11, True, tuple(ALL_CLASSES), _rb_arc(180, 90), "park"))
    edges.append(EdgeSpec("R_RB_N_E", "J_P3", "J_P4", 2, 11.11, True, tuple(ALL_CLASSES), _rb_arc(90, 0), "park"))
    edges.append(EdgeSpec("R_RB_E_S", "J_P4", "J_P1", 2, 11.11, True, tuple(ALL_CLASSES), _rb_arc(360, 270), "park"))

    # Residential & Parkside streets (1-lane narrow streets, no lorries)
    add_two_way("R_P2_P5", "R_P5_P2", "J_P2", "J_P5", 1, 8.33, tuple(NO_LORRY_CLASSES), curve_offset=18.0, zone="residential")
    add_two_way("R_P5_M2", "R_M2_P5", "J_P5", "J_M2", 2, 11.11, tuple(NO_LORRY_CLASSES), curve_offset=-15.0, zone="civic")
    add_two_way("R_P3_M3", "R_M3_P3", "J_P3", "J_M3", 2, 13.89, curve_offset=25.0, zone="residential")

    # Hospital & North Ring
    add_two_way("R_M3_M4", "R_M4_M3", "J_M3", "J_M4", 2, 13.89, tuple(NO_LORRY_CLASSES), curve_offset=45.0, zone="hospital")
    add_two_way("R_P4_M4", "R_M4_P4", "J_P4", "J_M4", 2, 13.89, tuple(NO_LORRY_CLASSES), curve_offset=-20.0, zone="hospital")
    add_two_way("R_M4_M5", "R_M5_M4", "J_M4", "J_M5", 2, 13.89, curve_offset=28.0, zone="commercial")

    # East-South Industrial & Freight Bypass
    add_two_way("R_M5_P6", "R_P6_M5", "J_M5", "J_P6", 2, 13.89, curve_offset=-18.0, zone="commercial")
    add_two_way("R_P6_M6", "R_M6_P6", "J_P6", "J_M6", 2, 13.89, curve_offset=16.0, zone="industrial")
    add_two_way("R_M6_M7", "R_M7_M6", "J_M6", "J_M7", 2, 16.67, curve_offset=-24.0, zone="industrial")
    add_two_way("R_M7_M8", "R_M8_M7", "J_M7", "J_M8", 2, 13.89, curve_offset=22.0, zone="bypass")
    add_two_way("R_M8_M2", "R_M2_M8", "J_M8", "J_M2", 2, 13.89, curve_offset=-26.0, zone="civic")

    # One-way relief / local streets
    edges.append(EdgeSpec("R_M5_P4_1W", "J_M5", "J_P4", 1, 11.11, True, tuple(NO_LORRY_CLASSES), _arc_points(pos["J_M5"], pos["J_P4"], -25.0), "commercial"))
    edges.append(EdgeSpec("R_P5_M8_1W", "J_P5", "J_M8", 1, 8.33, True, tuple(LOCAL_LIGHT_CLASSES), _arc_points(pos["J_P5"], pos["J_M8"], -45.0), "residential"))

    return nodes, edges, entry_gateways, exit_gateways


def _vclass_str(classes: Iterable[VehicleClass]) -> str:
    return " ".join(SUMO_VCLASS_MAP[c] for c in classes)


def build_district_artifacts(output_dir: Path) -> tuple[Path, NetworkDefinition, SignalPlan]:
    """Compile SUMO .net.xml with netconvert (--lefthand true, unshifted) and extract NetworkDefinition."""
    output_dir.mkdir(parents=True, exist_ok=True)
    nodes, edges, entry_gateways, exit_gateways = get_district_specs()

    nod_path = output_dir / "district.nod.xml"
    edg_path = output_dir / "district.edg.xml"
    net_path = output_dir / "urban_district_v2.net.xml"
    net_json_path = output_dir / "urban_district_v2.network.json"
    meta_json_path = output_dir / "urban_district_v2.metadata.json"

    nod_lines = ["<nodes>"]
    for n in nodes:
        ntype = "traffic_light" if n.has_signal else "priority"
        nod_lines.append(f'  <node id="{n.junction_id}" x="{n.x:.2f}" y="{n.y:.2f}" type="{ntype}"/>')
    nod_lines.append("</nodes>")
    nod_path.write_text("\n".join(nod_lines), encoding="utf-8")

    edg_lines = ["<edges>"]
    for e in edges:
        allow = _vclass_str(e.allowed_classes)
        shape_attr = ""
        if e.shape:
            shape_str = " ".join(f"{x:.2f},{y:.2f}" for x, y in e.shape)
            shape_attr = f' shape="{shape_str}"'
        edg_lines.append(
            f'  <edge id="{e.road_id}" from="{e.from_id}" to="{e.to_id}" '
            f'numLanes="{e.num_lanes}" speed="{e.speed_mps:.2f}" allow="{allow}"{shape_attr}/>'
        )
    edg_lines.append("</edges>")
    edg_path.write_text("\n".join(edg_lines), encoding="utf-8")

    subprocess.run(
        [
            NETCONVERT_EXE,
            "-n", str(nod_path),
            "-e", str(edg_path),
            "-o", str(net_path),
            "--lefthand", "true",
            "--no-turnarounds", "true",
            "--offset.disable-normalization", "true",
            "--tls.yellow.time", "3",
            "--tls.allred.time", "1",
            "--junctions.corner-detail", "5",
        ],
        capture_output=True,
        text=True,
        check=True,
    )

    sumo_net = sumolib.net.readNet(str(net_path), withPrograms=True)
    edge_spec_map = {e.road_id: e for e in edges}

    junction_defs: list[JunctionDef] = []
    for n in nodes:
        sn = sumo_net.getNode(n.junction_id)
        cx, cy = sn.getCoord()
        junction_defs.append(
            JunctionDef(
                junction_id=n.junction_id,
                name=n.name,
                junction_type=n.junction_type,
                is_managed=n.is_managed,
                position=Point3D(x_m=round(cx, 2), y_m=round(cy, 2), z_m=0.0),
                has_signal=n.has_signal,
            )
        )

    road_defs: list[RoadSegmentDef] = []
    for e in edges:
        se = sumo_net.getEdge(e.road_id)
        lanes: list[LaneDef] = []
        for idx, sl in enumerate(se.getLanes()):
            pts = [Point3D(x_m=round(px, 2), y_m=round(py, 2), z_m=0.0) for px, py in sl.getShape()]
            lanes.append(
                LaneDef(
                    lane_id=sl.getID(),
                    index=idx,
                    width_m=round(sl.getWidth(), 2),
                    speed_limit_mps=round(sl.getSpeed(), 2),
                    geometry=pts,
                    allowed_classes=list(e.allowed_classes),
                )
            )
        length_m = round(max(se.getLength(), 1.0), 2)
        cap = max(1, int((length_m / 7.0) * e.num_lanes))
        road_defs.append(
            RoadSegmentDef(
                road_id=e.road_id,
                from_junction_id=e.from_id,
                to_junction_id=e.to_id,
                length_m=length_m,
                speed_limit_mps=e.speed_mps,
                lane_count=e.num_lanes,
                capacity_vehicles=cap,
                is_one_way=e.is_one_way,
                lanes=lanes,
            )
        )

    turns: list[TurnDef] = []
    conn_to_mid: dict[tuple[str, str], str] = {}
    for e in edges:
        se = sumo_net.getEdge(e.road_id)
        for to_edge, conns in se.getOutgoing().items():
            to_id = to_edge.getID()
            if to_id not in edge_spec_map:
                continue
            allowed = [c for c in e.allowed_classes if c in edge_spec_map[to_id].allowed_classes]
            if not allowed:
                allowed = list(e.allowed_classes)
            for conn in conns:
                fl = conn.getFromLane().getID()
                tl = conn.getToLane().getID()
                mid = f"M_{fl}_TO_{tl}"
                if (fl, tl) in conn_to_mid:
                    continue
                conn_to_mid[(fl, tl)] = mid
                turns.append(
                    TurnDef(
                        movement_id=mid,
                        junction_id=e.to_id,
                        from_road_id=e.road_id,
                        from_lane_id=fl,
                        to_road_id=to_id,
                        to_lane_id=tl,
                        allowed_classes=allowed,
                    )
                )

    signal_groups: list[SignalGroupDef] = []
    plan_entries: list[SignalPlanEntry] = []

    for n in nodes:
        if not n.has_signal:
            continue
        tls = sumo_net.getTLSSecure(n.junction_id)
        progs = tls.getPrograms()
        prog = progs.get("0") or next(iter(progs.values()))
        link_to_mid: dict[int, str] = {}
        for link_idx, link_list in tls.getLinks().items():
            for link in link_list:
                fl = link[0].getID()
                tl = link[1].getID()
                if (fl, tl) in conn_to_mid:
                    link_to_mid[link_idx] = conn_to_mid[(fl, tl)]

        phases: list[SignalPhaseDef] = []
        green_idx = 0
        for rp in prog.getPhases():
            state = rp.state
            if "G" not in state and "g" not in state:
                continue
            mids = sorted({link_to_mid[i] for i, ch in enumerate(state) if ch in ("G", "g") and i in link_to_mid})
            if not mids:
                continue
            dur = float(rp.duration)
            default_g = max(10.0, min(60.0, dur))
            phases.append(
                SignalPhaseDef(
                    phase_id=f"{n.junction_id}_P{green_idx}",
                    movement_ids=mids,
                    min_green_s=8.0,
                    max_green_s=90.0,
                    default_green_s=default_g,
                    yellow_s=3.0,
                    all_red_s=1.0,
                )
            )
            green_idx += 1

        if not phases:
            jmids = [t.movement_id for t in turns if t.junction_id == n.junction_id]
            phases.append(
                SignalPhaseDef(
                    phase_id=f"{n.junction_id}_P0",
                    movement_ids=jmids,
                    min_green_s=8.0,
                    max_green_s=90.0,
                    default_green_s=25.0,
                    yellow_s=3.0,
                    all_red_s=1.0,
                )
            )

        transitions = [
            PhaseTransitionDef(from_phase_id=phases[i].phase_id, to_phase_id=phases[j].phase_id)
            for i in range(len(phases))
            for j in range(len(phases))
            if i != j
        ]
        signal_groups.append(
            SignalGroupDef(junction_id=n.junction_id, phases=phases, valid_transitions=transitions)
        )
        for p in phases:
            plan_entries.append(
                SignalPlanEntry(junction_id=n.junction_id, phase_id=p.phase_id, green_duration_s=p.default_green_s)
            )

    network = NetworkDefinition(
        network_id="brain-urban-district-v2",
        junctions=junction_defs,
        roads=road_defs,
        permitted_turns=turns,
        signal_groups=signal_groups,
        entry_gateways=entry_gateways,
        exit_gateways=exit_gateways,
    )
    default_plan = SignalPlan(
        plan_id="manual-default-v2",
        network_id=network.network_id,
        entries=plan_entries,
    )

    junction_shapes: dict[str, list[list[float]]] = {}
    for n in nodes:
        if n.junction_type == JunctionType.GATEWAY:
            continue
        sn = sumo_net.getNode(n.junction_id)
        raw_shape = sn.getShape()
        if raw_shape and len(raw_shape) >= 3:
            junction_shapes[n.junction_id] = [[round(px, 2), round(py, 2)] for px, py in raw_shape]

    net_json_path.write_text(network.model_dump_json(indent=2), encoding="utf-8")
    meta = {
        "network_id": network.network_id,
        "traffic_convention": "left_hand_traffic",
        "bounds_m": {"min_x": -750, "max_x": 750, "min_y": -750, "max_y": 750},
        "roundabout": {"center_x": -60.0, "center_y": 240.0, "ring_radius_m": 65.0, "island_radius_m": 46.0},
        "junction_shapes": junction_shapes,
        "zones": {e.road_id: e.zone for e in edges},
        "landmarks": [
            {"id": "hospital_main", "type": "hospital", "name": "City General Hospital", "x_m": 440.0, "y_m": 460.0},
            {"id": "police_hq", "type": "police", "name": "Central Police HQ", "x_m": -450.0, "y_m": 150.0},
            {"id": "central_park", "type": "park", "name": "Central Botanical Park", "x_m": -60.0, "y_m": 240.0},
            {"id": "sw_park", "type": "park", "name": "Parkside Green", "x_m": -500.0, "y_m": -220.0},
            {"id": "industrial_yard", "type": "industrial", "name": "SE Freight Depot", "x_m": 540.0, "y_m": -470.0},
            {"id": "commercial_plaza", "type": "commercial", "name": "Skyline Commercial Tower", "x_m": 130.0, "y_m": -120.0},
        ],
        "sumo_net_file": str(net_path.name),
    }
    meta_json_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return net_path, network, default_plan


if __name__ == "__main__":
    out = Path("data/networks")
    net_path, net_def, plan = build_district_artifacts(out)
    managed = sum(1 for j in net_def.junctions if j.is_managed)
    passive = sum(1 for j in net_def.junctions if not j.is_managed and j.junction_type.value != "gateway")
    print(
        f"Built {net_def.network_id}: "
        f"{managed} managed junctions, {passive} passive intersections, "
        f"{len(net_def.roads)} roads, {len(net_def.permitted_turns)} turns, "
        f"{len(net_def.entry_gateways)} entry / {len(net_def.exit_gateways)} exit gateways"
    )
