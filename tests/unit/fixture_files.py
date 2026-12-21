import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from tests.contracts.samples import SAMPLES

# Fields the orchestrator fills in, which a model never writes.
STAMPS: dict[str, Any] = {
    "run_id": "run",
    "depth": 1,
    "attempt": 2,
    "segment_id": "seg-001",
    "term_id": "period",
    "sense_id": "period-oscillation",
    "sim_id": "run:seg-003",
    "kind": "scene",
    "alt_text": "text",
    "image_uri": None,
    "mermaid_source": None,
    "audio_uri": "s3://audio",
    "wav_uri": "s3://audio",
    "restatements": [],
    "equation_verdicts": [],
    "provenance": SAMPLES["Provenance"],
}


def load[T: BaseModel](path: Path, model: type[T], **values: Any) -> T:
    """The last reply in a fixture file, completed as the orchestrator does it."""
    content = json.loads(path.read_text(encoding="utf-8"))["replies"][-1]["response"]
    for segment in content.get("segments", []):
        segment["word_count"] = len(segment["narration"].split())
    stamps = {k: v for k, v in STAMPS.items() if k in model.model_fields and k not in content}
    return model.model_validate(stamps | content | values)
