"""Write the report of the last stand-in run of a concept.

    python -m orchestrator.run_report pendulum

It reads evals/runs/<concept>/: the run summary that run_real wrote (run_events and model_calls)
and the raw answers the client saved. It writes docs/runs/<concept>_<date>.md.
"""

import argparse
import json
import sys
from collections import Counter, defaultdict
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from orchestrator.clients.openai_compatible import slug

LABEL = "stand-in"
RAW_LIMIT = 4000  # characters of raw text per failure, so one runaway answer cannot bury the rest


def load(folder: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """The newest run summary and every raw answer saved for the concept."""
    summaries = sorted(folder.glob("run-*.json"), key=lambda path: path.stat().st_mtime)
    if not summaries:
        raise FileNotFoundError(f"no run summary in {folder}")
    summary = json.loads(summaries[-1].read_text(encoding="utf-8"))
    captures = [
        json.loads(path.read_text(encoding="utf-8")) for path in sorted(folder.glob("*/*.json"))
    ]
    return summary, captures


def raw_text(capture: dict[str, Any]) -> str:
    response = capture["response"]
    if isinstance(response, dict) and response.get("choices"):
        text = str(response["choices"][0].get("message", {}).get("content") or "")
    else:
        text = response if isinstance(response, str) else json.dumps(response, ensure_ascii=False)
    return text if len(text) <= RAW_LIMIT else text[:RAW_LIMIT] + f"\n[... {len(text)} characters]"


def fence(text: str) -> str:
    return "````text\n" + text + "\n````"


def render(summary: dict[str, Any], captures: list[dict[str, Any]], day: date) -> str:
    concept, depth = summary["concept"], summary["depth"]
    lines = [
        f"# Stand-in run: {concept}, depth {depth}, {day.isoformat()}",
        "",
        f"Every result in this report is **{LABEL}**: hosted models took the place of the pinned",
        "models, which are not served yet. Nothing here measures the pinned models.",
        "",
        f"- Run: `{summary['run_id']}` ({LABEL})",
        f"- Status: {summary['status']} ({LABEL})",
        f"- Failure reason: {summary.get('failure_reason') or 'none'} ({LABEL})",
        f"- Workers that replayed fixtures: {', '.join(summary.get('fixture_workers', []))}",
        "",
        "## Models",
        "",
        "| Role | Provider | Model id | Label |",
        "|---|---|---|---|",
    ]
    models = sorted({(c["role"], c["provider"], c["model_id"]) for c in captures})
    lines += [f"| {role} | {provider} | `{model}` | {LABEL} |" for role, provider, model in models]
    if not models:
        lines.append(f"| none | no answer was saved | | {LABEL} |")

    lines += [
        "",
        "## Valid output by role",
        "",
        "| Role | Model id | Calls | Valid | Schema errors | Transient errors | Label |",
        "|---|---|---|---|---|---|---|",
    ]
    counts: dict[tuple[str, str], Counter[str]] = defaultdict(Counter)
    for call in summary["calls"]:
        counts[(call["role"], call["model_id"])][call["status"]] += 1
    for (role, model), count in sorted(counts.items()):
        valid = count["ok"] + count["tool_call"]
        lines.append(
            f"| {role} | `{model}` | {sum(count.values())} | {valid} | {count['schema_error']}"
            f" | {count['transient_error']} | {LABEL} |"
        )

    lines += ["", "## Failures", ""]
    by_hash = {c["output_hash"]: c for c in captures if c.get("output_hash")}
    failures = 0
    for call in summary["calls"]:
        if call["status"] != "schema_error":
            continue
        failures += 1
        capture = by_hash.get(call["output_hash"])
        lines += [
            f"### {call['role']}: schema error ({LABEL})",
            "",
            f"Model `{call['model_id']}`, prompt `{call['prompt_version']}`,"
            f" output hash `{call['output_hash']}`.",
            "",
            fence(raw_text(capture)) if capture else "The raw answer was not saved.",
            "",
        ]
    for capture in captures:
        if capture["status"] == 200:
            continue
        failures += 1
        lines += [
            f"### {capture['role']} ({capture['job']}): HTTP {capture['status']} ({LABEL})",
            "",
            f"Model `{capture['model_id']}` at {capture['provider']}, {capture['timestamp']}.",
            "",
            fence(raw_text(capture)),
            "",
        ]
    if not failures:
        lines += ["No call failed.", ""]

    lines += ["## run_events", "", f"In order of their sequence number ({LABEL}).", ""]
    for event in summary["events"]:
        payload = json.dumps(event["payload"], ensure_ascii=False, sort_keys=True)
        if len(payload) > 200:
            payload = payload[:200] + "..."
        lines.append(f"{event['seq']}. `{event['type']}` {payload}")

    written = "yes" if summary["package_written"] else "no"
    lines += [
        "",
        "## Package",
        "",
        f"A depth {depth} package was written: **{written}** ({LABEL}).",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m orchestrator.run_report")
    parser.add_argument("concept")
    parser.add_argument("--runs", type=Path, default=Path("evals/runs"))
    parser.add_argument("--out", type=Path, default=Path("docs/runs"))
    args = parser.parse_args(argv)
    name = slug(args.concept)
    summary, captures = load(args.runs / name)
    day = datetime.now(UTC).date()
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / f"{name}_{day.isoformat()}.md"
    path.write_text(render(summary, captures, day), encoding="utf-8")
    sys.stderr.write(f"report in {path}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
