"""Load offline perception results from the local processed-data directory."""

import json
import os
from pathlib import Path

from backend.contracts import PerceptionOutput
from backend.core.mock_adapters import perceptions as mock_perceptions

PROCESSED_DIR = (Path(__file__).resolve().parents[2] / "data" / "processed").resolve()


def configured_path():
    value = os.environ.get("TRAFFICGRID_PERCEPTION_JSON")
    if not value:
        return None
    path = Path(value).resolve()
    if not path.is_relative_to(PROCESSED_DIR) or path.suffix.lower() != ".json":
        raise ValueError("Perception JSON must be a JSON file inside data/processed")
    return path


def load_perceptions():
    path = configured_path()
    if path is None:
        return mock_perceptions()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        output = PerceptionOutput.model_validate(payload).model_dump(mode="json")
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"Cannot load configured perception output: {exc}") from exc
    output["warnings"].append("Processed prerecorded video; observations are not live.")
    if output["annotated_video_path"]:
        video = annotated_video_path(output)
        if video is not None:
            output["annotated_video_url"] = "/api/perception/annotated-video"
    return [output]


def annotated_video_path(output):
    value = output.get("annotated_video_path")
    if not value:
        return None
    path = Path(value).resolve()
    if not path.is_relative_to(PROCESSED_DIR) or path.suffix.lower() != ".mp4" or not path.is_file():
        return None
    return path
