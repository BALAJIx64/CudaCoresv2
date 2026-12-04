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
    max_duration_s: float | None = Field(default=None, gt=0, le=3600)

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
            total_frames = job.get("total_frames") or 0
            stride = max(1, int(config.get("frame_stride", 1)))
            expected_frames = max(1, (total_frames + stride - 1) // stride) if total_frames else None
            job.update(status="processing", processed_frames=0, progress_pct=0.0, device="cuda:0")
            record = directory / "job.json"
            save(record, job)

            class ProgressTracker(VehicleTracker):
                def track_frame(self, frame):
                    detections = super().track_frame(frame)
                    job["processed_frames"] += 1
                    if expected_frames:
                        job["progress_pct"] = round(min(99.0, 100.0 * job["processed_frames"] / expected_frames), 1)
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
            job.update(status="completed", progress_pct=100.0,
                       annotated=bool(validated.annotated_video_path and annotation.is_file()))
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
    content_type = request.headers.get("content-type", "").split(";")[0].lower()
    is_multipart = content_type == "multipart/form-data"
    suffix = FORMATS.get(content_type)
    if not suffix and not is_multipart:
        raise HTTPException(415, "Send MP4, MOV or AVI as the raw video body or multipart/form-data")
    video_id = str(uuid4())
    directory = request.app.state.videos.root / video_id
    directory.mkdir(parents=True)
    size = 0
    try:
        if is_multipart:
            raw_ct = request.headers.get("content-type", "")
            raw_body = bytearray()
            async for chunk in request.stream():
                raw_body.extend(chunk)
                if len(raw_body) > LIMIT + 1024 * 1024:
                    raise HTTPException(413, "Video exceeds 256 MiB")
            from email.parser import BytesParser
            from email.policy import default as email_default
            msg = BytesParser(policy=email_default).parsebytes(
                f"Content-Type: {raw_ct}\r\nMIME-Version: 1.0\r\n\r\n".encode("utf-8") + bytes(raw_body)
            )
            file_part = next(
                (part for part in msg.iter_parts() if part.get_param("name", header="Content-Disposition") == "file"),
                None,
            )
            if file_part is None:
                raise HTTPException(422, "Multipart upload requires a 'file' field")
            file_ct = (file_part.get_content_type() or "").lower()
            suffix = FORMATS.get(file_ct)
            if not suffix:
                name = (file_part.get_filename() or "").lower()
                for ext in (".mp4", ".mov", ".avi"):
                    if name.endswith(ext):
                        suffix = ext
                        break
            if not suffix:
                raise HTTPException(415, "Send MP4, MOV or AVI video")
            payload = file_part.get_payload(decode=True) or b""
            size = len(payload)
            if size > LIMIT:
                raise HTTPException(413, "Video exceeds 256 MiB")
            source = "source" + suffix
            await run_in_threadpool((directory / source).write_bytes, payload)
        else:
            source = "source" + suffix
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
                if not cap.isOpened() or not cap.read()[0]:
                    return None
                total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
                fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
                return {"total_frames": total_frames, "fps": round(fps, 3) if fps > 0 else None}
            finally:
                cap.release()
        meta = await run_in_threadpool(probe) if size else None
        if not size or meta is None:
            raise HTTPException(422, "Unable to decode this video")
        job = dict(video_id=video_id, status="uploaded", source=source, bytes=size,
                   total_frames=meta["total_frames"], fps=meta["fps"], processed_frames=0, progress_pct=0.0)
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
