"""Minimal FastAPI application shell for Brain V2."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from shared.constants import SCHEMA_VERSION
from simulation.adapters.mock_simulator import MockSimulator

app = FastAPI(title="Brain V2", version=SCHEMA_VERSION)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_engine = MockSimulator()


@app.get("/api/v1/health")
def health() -> dict[str, str]:
    return {"status": "ok", "schema_version": SCHEMA_VERSION}


@app.get("/api/v1/capabilities")
def capabilities() -> dict:
    return _engine.get_capabilities().model_dump(mode="json")
