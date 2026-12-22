"""Builds the depth 1 pendulum package the player is tested with, from the fixtures in this folder.

    py -3.12 evals/fixtures/pendulum/make_package.py

Hand-written test data, not model output: the story, timings, terms and simulation all come from
the fixture replies. The file is checked against the ConceptPackage contract when it is written
and again in tests/contracts/test_web_fixture.py.
"""

import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
ROOT = HERE.parents[2]
OUT = ROOT / "apps" / "web" / "src" / "player" / "pendulum.package.json"
sys.path[:0] = [str(ROOT / "packages")]

from contracts.models.package import ConceptPackage  # noqa: E402


def reply(name: str) -> Any:
    return json.loads((HERE / f"{name}.json").read_text(encoding="utf-8"))["replies"][0]["response"]


def build() -> dict[str, Any]:
    story, words = reply("storyteller"), reply("align")["words"]
    bounds = {b["segment_id"]: b for b in reply("tts")["boundaries"]}
    # The golden widget speaks the host message protocol of Section 14.2; maker.json does not.
    maker = json.loads((ROOT / "evals/fixtures/sims/maker.pendulum.json").read_text("utf-8"))[
        "replies"
    ][0]["response"]
    segments = []
    for item in story["segments"]:
        id_ = item["segment_id"]
        visual = None
        if item["visual"]["kind"] != "none":
            kind = "mermaid" if item["visual"]["kind"] == "mermaid" else "scene"
            if item["equation"]:
                kind = "equation"
            visual = {
                "run_id": "fixture-run",
                "segment_id": id_,
                "kind": kind,
                "image_uri": None if kind == "mermaid" else f"/fixtures/pendulum/{id_}.png",
                "mermaid_source": item["visual"]["spec"] if kind == "mermaid" else None,
                "mermaid_ok": True if kind == "mermaid" else None,
                "alt_text": item["visual"]["alt_text"],
                "width": 1280,
                "height": 720,
                "provenance": None,
            }
        sim = None
        if item["animation"]["kind"] == "simulation":
            sim = {
                "sim_id": maker["sim_id"],
                "status": "passed",
                "object_uri": f"/v1/simulations/{maker['sim_id']}",
                "fallback_visual_uri": None,
                "controls": maker["controls"],
                "playback_api": maker["playback_api"],
                "static_frame_t": maker["static_frame_t"],
            }
        segments.append(
            {
                "segment_id": id_,
                "title": None,
                "narration": item["narration"],
                "start_s": bounds[id_]["start_s"],
                "end_s": bounds[id_]["end_s"],
                "words": [word for word in words if word["segment_id"] == id_],
                "terms_introduced": item["terms_introduced"],
                "equation": item["equation"],
                "visual": visual,
                "sim": sim,
                "status": "passed",
                "reviewer_summary": None,
            }
        )
    first_use = {
        term: s["segment_id"] for s in reversed(segments) for term in s["terms_introduced"]
    }
    labels = {"restoring-force": "restoring force"}
    terms = [
        {
            "term_id": term,
            "label": labels.get(term, term),
            "gloss": reply(f"term_writer.{term}")["gloss"],
            "audio_url": None,  # term clips are Phase 8
            "segment_id": first_use[term],
        }
        for s in segments
        for term in s["terms_introduced"]
    ]
    package = {
        "concept_id": "fixture-pendulum",
        "version": "1.0.0",
        "depth": 1,
        "title": story["title"],
        "summary": story["summary"],
        "duration_s": reply("tts")["duration_s"],
        "audio_url": "/fixtures/pendulum/narration.wav",
        "audio_mp3_url": "/fixtures/pendulum/narration.mp3",
        "segments": segments,
        "intuition_map": story["intuition_map"],
        "terms": terms,
        "graph_links": {
            "concept_id": "fixture-pendulum",
            "prerequisites": [
                {"concept_id": "fixture-gravity", "title": "Gravity", "relation": "requires"}
            ],
            "follow_ups": [
                {
                    "concept_id": "fixture-spring",
                    "title": "Mass on a spring",
                    "relation": "extends",
                },
                {
                    "concept_id": "fixture-rotation",
                    "title": "Circular motion",
                    "relation": "contrasts_with",
                },
            ],
        },
        "status": "completed",
        "provenance": {
            "run_id": "fixture-run",
            "prompt_version": "storyteller.user.v1+storyteller.system.v1",
            "models": [],
            "family_check": {"story": "deepseek", "maker": "qwen", "review": "mistral"},
            "verdicts": [],
            "answers": {"run_id": "fixture-run", "answers": []},
            "created_at": "2026-12-22T00:00:00Z",
        },
    }
    return ConceptPackage.model_validate(package).model_dump(mode="json")


if __name__ == "__main__":
    OUT.write_text(json.dumps(build(), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(OUT)  # noqa: T201
