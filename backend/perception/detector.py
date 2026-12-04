"""YOLO11n + ByteTrack vehicle detector and persistent tracker wrapper."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.perception.analytics import TrackDetection

# Standard COCO vehicle class IDs: 2=car, 3=motorcycle, 5=bus, 7=truck
DEFAULT_VEHICLE_CLASSES: tuple[int, ...] = (2, 3, 5, 7)
DEFAULT_WEIGHTS_NAME = "yolo11n.pt"
REPO_WEIGHTS_PATH = Path(__file__).resolve().parents[2] / "models" / "perception" / DEFAULT_WEIGHTS_NAME


def resolve_device(requested: str = "auto") -> tuple[str, list[str]]:
    """Resolve inference device, checking CUDA availability before selecting GPU."""
    warnings: list[str] = []
    req = (requested or "auto").strip().lower()

    cuda_available = False
    try:
        import torch  # type: ignore[import-not-found]

        cuda_available = bool(torch.cuda.is_available())
    except ImportError:
        cuda_available = False

    if req == "cpu":
        return "cpu", warnings

    if req.startswith("cuda"):
        if cuda_available:
            return req, warnings
        warnings.append(
            f"Requested device {requested!r} but CUDA is unavailable; falling back to CPU."
        )
        return "cpu", warnings

    if req == "auto":
        if cuda_available:
            return "cuda:0", warnings
        warnings.append("CUDA unavailable; running perception inference on CPU.")
        return "cpu", warnings

    warnings.append(f"Unrecognized device {requested!r}; falling back to CPU.")
    return "cpu", warnings


def resolve_weights_path(weights_path: str | None = None) -> str:
    """Resolve YOLO11n weights path, preferring explicit config or local models/perception."""
    if weights_path:
        return str(weights_path)
    if REPO_WEIGHTS_PATH.is_file():
        return str(REPO_WEIGHTS_PATH)
    return DEFAULT_WEIGHTS_NAME


class VehicleTracker:
    """Lazy-loading YOLO11n + ByteTrack wrapper producing TrackDetection lists per frame."""

    def __init__(
        self,
        *,
        weights_path: str | None = None,
        device: str = "auto",
        confidence_threshold: float = 0.25,
        vehicle_classes: tuple[int, ...] = DEFAULT_VEHICLE_CLASSES,
        tracker_config: str = "bytetrack.yaml",
    ) -> None:
        self.weights_path = resolve_weights_path(weights_path)
        self.device, self.device_warnings = resolve_device(device)
        self.confidence_threshold = float(confidence_threshold)
        self.vehicle_classes = list(vehicle_classes)
        self.tracker_config = tracker_config
        self._model: Any = None

    def _ensure_model(self) -> Any:
        if self._model is not None:
            return self._model
        try:
            from ultralytics import YOLO  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "ultralytics is required for video inference. "
                "Install dependencies from backend/perception/requirements.txt."
            ) from exc
        self._model = YOLO(self.weights_path)
        return self._model

    def track_frame(self, frame: Any) -> list[TrackDetection]:
        """Run YOLO11n + ByteTrack on a single BGR OpenCV frame."""
        model = self._ensure_model()
        results = model.track(
            frame,
            persist=True,
            tracker=self.tracker_config,
            classes=self.vehicle_classes,
            conf=self.confidence_threshold,
            device=self.device,
            verbose=False,
        )
        if not results:
            return []

        result = results[0]
        boxes = getattr(result, "boxes", None)
        if boxes is None or boxes.id is None or len(boxes) == 0:
            return []

        xyxy_list = boxes.xyxy.cpu().tolist()
        id_list = boxes.id.int().cpu().tolist()
        conf_list = boxes.conf.cpu().tolist() if boxes.conf is not None else [1.0] * len(id_list)
        cls_list = boxes.cls.int().cpu().tolist() if boxes.cls is not None else [2] * len(id_list)
        names = getattr(result, "names", {}) or {}

        detections: list[TrackDetection] = []
        for xyxy, track_id, conf, cls_id in zip(xyxy_list, id_list, conf_list, cls_list):
            x1, y1, x2, y2 = (float(xyxy[0]), float(xyxy[1]), float(xyxy[2]), float(xyxy[3]))
            cx = (x1 + x2) / 2.0
            cy = (y1 + y2) / 2.0
            class_name = str(names.get(int(cls_id), f"class_{cls_id}"))
            detections.append(
                TrackDetection(
                    track_id=int(track_id),
                    centroid=(cx, cy),
                    bbox_xyxy=(x1, y1, x2, y2),
                    class_name=class_name,
                    confidence=float(conf),
                )
            )
        return detections
