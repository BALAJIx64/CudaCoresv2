"""Local application records. Writers publish complete JSON files atomically."""
import json
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
STORE = ROOT / "data" / "processed" / "brain"


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(uuid4().hex + ".tmp")
    temporary.write_text(json.dumps(value, allow_nan=False), encoding="utf-8")
    temporary.replace(path)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))
