"""Operator-reviewed scenario inputs on Member 2's connected v1 road network."""
from typing import Literal
from uuid import UUID, uuid4
from threading import Lock

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field, model_validator

from backend.api.videos import Input, Point, job_path
from backend.contracts.models import EdgeId, ScenarioConfig, ScenarioIncident
from backend.core.records import STORE, save, read
from backend.simulation.network import route
from backend.simulation.scenarios import default_scenario

router = APIRouter(prefix="/api/scenarios")
NETWORK = "four-junction-v1"


class Draft(Input):
    name: str = Field(min_length=1, max_length=120)
    network_mode: Literal["benchmark", "manual", "imported"]
    network_id: str = Field(default=NETWORK, min_length=1, max_length=80)

    @model_validator(mode="after")
    def check_network(self):
        if self.network_mode in ("benchmark", "manual") and self.network_id != NETWORK:
            raise ValueError(f"Supported benchmark/manual network_id is {NETWORK}")
        if self.network_mode == "imported":
            raise ValueError("No imported geographical network is loaded; select benchmark or manual mode")
        return self


class RoadView(Input):
    edge_id: EdgeId
    lane_index: Literal[0] = 0
    image_centerline: list[Point] = Field(min_length=2, max_length=128)


class DemandInput(Input):
    origin_edge: EdgeId
    destination_edge: EdgeId
    source: Literal["operator", "measured"]
    vehicles_per_min: float | None = Field(None, ge=0, le=120)
    reason: str = Field(min_length=1, max_length=256)


class Review(Input):
    video_id: UUID | None = None
    observation_index: int = Field(default=0, ge=0)
    visible_roads: list[RoadView] = Field(default_factory=list, max_length=32)
    demand: list[DemandInput] = Field(min_length=1, max_length=32)
    incidents: list[ScenarioIncident] = Field(default_factory=list, max_length=8)
    incident_review: str = Field(min_length=1, max_length=256)
    duration_s: int = Field(default=300, ge=1, le=3600)
    seed: int = Field(default=42, ge=0)
    confirmed: Literal[True]

    @model_validator(mode="after")
    def check_routes(self):
        measured = {x.origin_edge for x in self.demand if x.source == "measured"}
        for item in self.demand:
            route(item.origin_edge, item.destination_edge)
            if item.source == "measured" and (item.vehicles_per_min is not None or
                    sum(x.origin_edge == item.origin_edge for x in self.demand) != 1):
                raise ValueError("A measured origin needs one destination assumption and no rate override")
            if item.source == "operator" and item.vehicles_per_min is None:
                raise ValueError("Operator demand requires a rate")
        if measured and not self.video_id:
            raise ValueError("Measured demand requires an observation")
        if any(i.end_s > self.duration_s for i in self.incidents):
            raise ValueError("Incident ends outside the run")
        return self


class Catalog:
    def __init__(self, root=STORE / "scenarios"):
        self.root = root
        self.lock = Lock()

    def all(self):
        return [read(p) for p in self.root.glob("*.json")]

    def ids(self):
        return {"incident_b", *(d["scenario_id"] for d in self.all())}

    def scenarios(self):
        return [default_scenario(), *(d["config"] for d in self.all() if d.get("config"))]

    def get(self, sid):
        return next((s for s in self.all() if s["scenario_id"] == sid), None)

    def write(self, draft):
        save(self.root / (draft["scenario_id"] + ".json"), draft)


@router.post("", status_code=201)
def create(draft: Draft, request: Request):
    record = dict(draft.model_dump(), scenario_id=str(uuid4()), status="draft")
    request.app.state.catalog.write(record)
    return record


@router.get("/catalog")
def catalog(request: Request):
    return [dict(name="Four-junction benchmark", status="confirmed", network_mode="benchmark",
                 network_id=NETWORK, scenario_id="incident_b", config=default_scenario()), *request.app.state.catalog.all()]


@router.get("/{sid}")
def inspect(sid: str, request: Request):
    for item in catalog(request):
        if item["scenario_id"] == sid:
            return item
    raise HTTPException(404, "Scenario not found")


@router.post("/{sid}/confirm")
def confirm(sid: UUID, review: Review, request: Request):
    store = request.app.state.catalog
    with store.lock:
        record = inspect(str(sid), request)
        if record["status"] != "draft":
            raise HTTPException(409, "Create a new draft to change confirmed inputs")
        rates = {}
        observation = None
        if review.video_id:
            path = job_path(request, review.video_id)
            job = read(path)
            if job["status"] != "completed" or job["config"]["scenario_id"] != str(sid):
                raise HTTPException(409, "Select a completed video associated with this scenario")
            result = read(path.parent / "result.json")
            if review.observation_index >= len(result["observations"]):
                raise HTTPException(422, "Observation index unavailable")
            observation = result["observations"][review.observation_index]
            from backend.contracts.topology import EDGE_ENDPOINTS
            for road in review.visible_roads:
                if (result["junction_id"] not in EDGE_ENDPOINTS[road.edge_id] or
                        len(set(road.image_centerline)) < 2):
                    raise HTTPException(422, "Visible road must meet the selected junction and have distinct points")
            visible = {r.edge_id for r in review.visible_roads}
            incoming = {line["edge_id"] for line in job["config"]["directional_lines"] if line["direction"] == "incoming"}
            rates = {flow["edge_id"]: flow["vehicles_per_min"] for flow in observation["directional_flows"]
                     if flow["edge_id"] in visible & incoming and job["config"]["calibration_reference"]}
        if record["network_mode"] == "manual" and not (review.video_id and review.visible_roads):
            raise HTTPException(422, "Manual mode requires a processed video and visible lane geometry")
        demand = []
        demand_provenance = []
        calibration_ref = job["config"].get("calibration_reference") if review.video_id else None
        for item in review.demand:
            rate = rates.get(item.origin_edge) if item.source == "measured" else item.vehicles_per_min
            if rate is None or rate > 120:
                raise HTTPException(422, "Usable calibrated incoming rate unavailable for the selected origin")
            demand.append(dict(origin_edge=item.origin_edge, destination_edge=item.destination_edge, vehicles_per_min=rate))
            demand_provenance.append({
                "origin_edge": item.origin_edge,
                "destination_edge": item.destination_edge,
                "source": item.source,
                "vehicles_per_min": rate,
                "reason": item.reason,
                "video_id": str(review.video_id) if item.source == "measured" else None,
                "observation_index": review.observation_index if item.source == "measured" else None,
                "calibration_reference": calibration_ref if item.source == "measured" else None,
            })
        provenance = {
            "network_mode": record["network_mode"],
            "network_id": record["network_id"],
            "demand": demand_provenance,
            "visible_roads": [
                {"edge_id": r.edge_id, "lane_index": r.lane_index, "source": "operator_configured"}
                for r in review.visible_roads
            ],
            "incidents": {
                "source": "operator_configured",
                "count": len(review.incidents),
                "review": review.incident_review,
            },
        }
        config = ScenarioConfig(scenario_id=str(sid), mode="baseline", seed=review.seed, duration_s=review.duration_s,
                                demand=demand, incidents=review.incidents)
        record.update(status="confirmed", review=review.model_dump(mode="json"), observation=observation,
                      config=config.model_dump(mode="json"), provenance=provenance, incident_source="operator")
        store.write(record)
        return record
