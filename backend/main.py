from fastapi import FastAPI

from backend.contracts import HealthResponse

app = FastAPI(title="TrafficGrid AI")


@app.get("/api/health")
def health() -> HealthResponse:
    return HealthResponse(status="ok")
