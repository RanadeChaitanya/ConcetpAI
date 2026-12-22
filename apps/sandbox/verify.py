"""Verification of simulation widgets (spec Section 14), without any model."""

import json
import subprocess
from pathlib import Path

from contracts.models.simulation import SimFailure

HERE = Path(__file__).parent
SCAN_TIMEOUT_S = 30


def static_scan(html: str) -> SimFailure | None:
    """Section 14.1. The first finding, in document order, or None when the widget is clean."""
    done = subprocess.run(
        ["node", str(HERE / "static_scan.js")],
        input=html.encode(),
        capture_output=True,
        timeout=SCAN_TIMEOUT_S,
        check=True,
    )
    failures = json.loads(done.stdout)["failures"]
    if not failures:
        return None
    first = min(failures, key=lambda failure: failure["line"] or 0)
    return SimFailure(stage="static_scan", message=first["message"][:800], line=first["line"])
