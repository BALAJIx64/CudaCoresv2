"""Upload and process recorded video using a single GPU worker per application."""
from concurrent.futures import ThreadPoolExecutor
from typing import Annotated, Literal
from uuid import UUID, uuid4
import shutil
import threading

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator
from starlette.concurrency import run_in_threadpool

from backend.contracts.models import EdgeId, JunctionId, PerceptionOutput
from backend.contracts.topology import EDGE_ENDPOINTS
from backend.core.records import STORE, read, save
from backend.perception.detector import REPO_WEIGHTS_PATH, VehicleTracker
from backend.perception.pipeline import analyze_video

router = APIRouter(prefix="/api/videos")
LIMIT = 256 * 1024 * 1024
FORMATS = {"video/mp4": ".mp4", "video/quicktime": ".mov", "video/x-msvideo": ".avi"}
Unit = Annotated[float, Field(ge=0, le=1)]
Point = tuple[Unit, Unit]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Line(Input):
    line_id: str = Field(min_length=1, max_length=80)
    edge_id: EdgeId
    direction: Literal["incoming", "outgoing"]
    p1: Point
    p2: Point
    expected_side_sign: Literal[-1, 1]
    normalized: Literal[True] = True


class VideoConfig(Input):
    junction_id: JunctionId
    scenario_id: str = Field(min_length=1, max_length=80)
    calibration_reference: str | None = Field(default=None, min_length=1, max_length=256)
    directional_lines: list[Line] = Field(default_factory=list, max_length=32)
    frame_stride: int = Field(default=1, ge=1, le=60)
    window_s: float = Field(default=30, gt=0, le=600)

    @model_validator(mode="after")
    def check_mapping(self):
        if self.directional_lines and not self.calibration_reference:
            raise ValueError("Supply a calibration reference for mapped lines")
        seen = set()
        edges = set()
        for line in self.directional_lines:
            upstream, downstream = EDGE_ENDPOINTS[line.edge_id]
            junction = downstream if line.direction == "incoming" else upstream
            if junction != self.junction_id or line.p1 == line.p2 or line.line_id in seen or line.edge_id in edges:
                raise ValueError("Each line needs distinct endpoints and a unique ID and matching directional edge")
            edges.add(line.edge_id)
            seen.add(line.line_id)
        return self


class Videos:
    def __init__(self, root=STORE / "videos"):
        self.root = root
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="perception")
        self.lock = threading.Lock()
        for record in root.glob("*/job.json"):
            job = read(record)
            if job["status"] in ("queued", "processing"):
                save(record, dict(job, status="failed", error="Processing interrupted by application restart"))

    def process(self, directory, job):
        try:
            import torch
            if not torch.cuda.is_available() or not REPO_WEIGHTS_PATH.is_file():
                raise RuntimeError("CUDA and local yolo11n.pt are required")
            config = job["config"]
            job.update(status="processing", processed_frames=0, device="cuda:0")
            record = directory / "job.json"
            save(record, job)

            class ProgressTracker(VehicleTracker):
                def track_frame(self, frame):
                    detections = super().track_frame(frame)
                    job["processed_frames"] += 1
                    if job["processed_frames"] % 10 == 1:
                        save(record, job)
                    return detections

            tracker = ProgressTracker(device="cuda:0", weights_path=str(REPO_WEIGHTS_PATH))
            annotation = directory / "annotated.mp4"
            result = analyze_video(str(directory / job["source"]), config["junction_id"],
                                   dict(config, annotated_video_path=str(annotation)), tracker=tracker)
            validated = PerceptionOutput.model_validate(result)
            if not job["processed_frames"]:
                raise ValueError("Video has no decodable frames")
            save(directory / "result.json", validated.model_dump(mode="json"))
            job.update(status="completed", annotated=bool(validated.annotated_video_path and annotation.is_file()))
        except Exception as exc:
            job.update(status="failed", error=str(exc))
        save(directory / "job.json", job)


def job_path(request, video_id):
    path = request.app.state.videos.root / str(video_id) / "job.json"
    if not path.is_file():
        raise HTTPException(404, "Video not found")
    return path


@router.post("", status_code=201)
async def upload(request: Request):
    suffix = FORMATS.get(request.headers.get("content-type", "").split(";")[0].lower())
    if not suffix:
        raise HTTPException(415, "Send MP4, MOV or AVI as the raw video body")
    video_id = str(uuid4())
    directory = request.app.state.videos.root / video_id
    directory.mkdir(parents=True)
    source = "source" + suffix
    size = 0
    try:
        with (directory / source).open("xb") as output:
            async for chunk in request.stream():
                size += len(chunk)
                if size > LIMIT:
                    raise HTTPException(413, "Video exceeds 256 MiB")
                await run_in_threadpool(output.write, chunk)
        import cv2
        def probe():
            cap = cv2.VideoCapture(str(directory / source))
            try:
                return cap.isOpened() and cap.read()[0]
            finally:
                cap.release()
        if not size or not await run_in_threadpool(probe):
            raise HTTPException(422, "Unable to decode this video")
        job = dict(video_id=video_id, status="uploaded", source=source, bytes=size)
        save(directory / "job.json", job)
        return job
    except BaseException:
        shutil.rmtree(directory)
        raise


@router.post("/{video_id}/process", status_code=202)
def process(video_id: UUID, config: VideoConfig, request: Request):
    path = job_path(request, video_id)
    if config.scenario_id not in request.app.state.catalog.ids():
        raise HTTPException(404, "Scenario not found")
    videos = request.app.state.videos
    with videos.lock:
        job = read(path)
        if job["status"] not in ("uploaded", "failed"):
            raise HTTPException(409, "Already scheduled or completed")
        job.update(status="queued", config=config.model_dump(mode="json"), error=None)
        save(path, job)
        videos.pool.submit(videos.process, path.parent, job.copy())
        return job


@router.get("")
def list_videos(request: Request):
    return [read(path) for path in request.app.state.videos.root.glob("*/job.json")]


@router.get("/{video_id}")
def status(video_id: UUID, request: Request):
    return read(job_path(request, video_id))


@router.get("/{video_id}/observations")
def observations(video_id: UUID, request: Request):
    path = job_path(request, video_id)
    if read(path)["status"] != "completed":
        raise HTTPException(409, "Perception is not complete")
    return read(path.parent / "result.json")


@router.get("/{video_id}/annotated")
def footage(video_id: UUID, request: Request):
    path = job_path(request, video_id)
    if not read(path).get("annotated"):
        raise HTTPException(404, "Annotated footage unavailable")
    return FileResponse(path.parent / "annotated.mp4", media_type="video/mp4")
