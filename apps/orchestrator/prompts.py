"""The versioned prompt files, and the messages made from them (spec 13.2, 20.1)."""

import json
from functools import cache
from pathlib import Path
from typing import Any

PROMPTS = Path(__file__).parents[2] / "prompts"


@cache
def load(name: str) -> str:
    return (PROMPTS / f"{name}.md").read_text(encoding="utf-8").strip()


def data_block(value: Any) -> str:
    """JSON between the markers. It cannot contain a marker, so data cannot end its own block."""
    text = json.dumps(value, ensure_ascii=False)
    text = text.replace("<<<", "\\u003c" * 3).replace(">>>", "\\u003e" * 3)
    return f"<<<DATA\n{text}\nDATA>>>"


def render(prompt_version: str, data: dict[str, Any]) -> tuple[str, str]:
    """The system and the user message. A version names its files, joined by a plus sign."""
    names = prompt_version.split("+")
    system = "\n\n".join(load(name) for name in names if ".user." not in name)
    if "user_message" in data:  # the storyteller's message is a template of named fields
        glossary = data_block(data["glossary_context"])
        return system, f"{data['user_message']}\nGLOSSARY:\n{glossary}"
    # The markers of the user files are the ones of `data_block`.
    template = next((load(name) for name in names if ".user." in name), "<<<DATA\n{input}\nDATA>>>")
    return system, template.replace("<<<DATA\n{input}\nDATA>>>", data_block(data))
