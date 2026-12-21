"""Write JSON Schema snapshots and TypeScript types from the Pydantic models.

Run with `make contracts` after changing a model.
"""

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from pydantic.json_schema import models_json_schema

from contracts import VERSION
from contracts.models import ALL_MODELS

ROOT = Path(__file__).parent
SCHEMAS = ROOT / "schemas"
TYPESCRIPT = ROOT / "typescript" / "contracts.ts"


def snapshots() -> dict[str, str]:
    return {
        f"{name}.json": json.dumps(
            {"$id": f"contracts/{VERSION}/{name}", **model.model_json_schema()}, indent=2
        )
        + "\n"
        for name, model in ALL_MODELS.items()
    }


def without_field_titles(node: Any) -> Any:
    """Drop the titles Pydantic gives fields: the generator would make a type alias for each."""
    if isinstance(node, dict):
        return {
            key: without_field_titles(value)
            for key, value in node.items()
            if not (key == "title" and isinstance(value, str))
        }
    if isinstance(node, list):
        return [without_field_titles(item) for item in node]
    return node


def typescript() -> str:
    _, bundle = models_json_schema([(model, "validation") for model in ALL_MODELS.values()])
    pnpm = shutil.which("pnpm")
    if pnpm is None:
        raise SystemExit("pnpm is required to generate the TypeScript types")
    command = [pnpm, "exec", "json2ts", "--unreachableDefinitions", "--ignoreMinAndMaxItems"]
    result = subprocess.run(
        command,
        input=json.dumps({"title": "Contracts", "$defs": without_field_titles(bundle["$defs"])}),
        capture_output=True,
        encoding="utf-8",
        cwd=ROOT,
        check=True,
    )
    return result.stdout


def main() -> None:
    types = typescript()
    for old in SCHEMAS.glob("*.json"):
        old.unlink()
    for name, content in snapshots().items():
        (SCHEMAS / name).write_text(content, encoding="utf-8", newline="\n")
    TYPESCRIPT.write_text(types, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
