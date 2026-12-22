"""mermaid_validate (spec 6.6 and 9.3): the Mermaid parser in a Node worker. No model."""

import json
import shutil
import subprocess
from pathlib import Path

import structlog

from orchestrator.clients.base import ModelReply, ModelRequest, NotConfigured

SCRIPT = Path(__file__).parents[2] / "workers" / "mermaid" / "validate.mjs"
log = structlog.get_logger()


def validate(source: str, timeout_s: float = 30) -> tuple[bool, str | None]:
    """Parse the source with mermaid.parse. Needs Node and `pnpm install`."""
    node = shutil.which("node")
    if node is None or not (SCRIPT.parent / "node_modules" / "mermaid").is_dir():
        raise NotConfigured("diagram validation needs Node and `pnpm install`")
    done = subprocess.run(
        [node, str(SCRIPT)],
        input=json.dumps({"source": source}),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=timeout_s,
        check=True,
    )
    answer = json.loads(done.stdout)
    return bool(answer["ok"]), answer["error"]


class MermaidClient:
    """Answers a VisualRequest whose spec is Mermaid source."""

    def call(self, request: ModelRequest) -> ModelReply:
        # shortcut: one Node process per diagram, a long-running worker if diagrams get many.
        ok, error = validate(request.input["spec"], request.timeout_s)
        if error:
            log.info("mermaid_invalid", segment_id=request.subject, error=error)
        result = {"image_uri": None, "mermaid_ok": ok, "width": 0, "height": 0}
        return ModelReply(text=json.dumps(result), model_version="mermaid-parser")
