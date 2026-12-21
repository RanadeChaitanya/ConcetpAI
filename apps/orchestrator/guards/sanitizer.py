"""Rules applied to the learner's preferences after the sanitizer model (spec 13.2)."""

import re

from contracts.models.architect import SanitizerFlag

MAX_LENGTH = 300
# The delimiters are included, so preferences cannot close their own block in the prompt.
ROLE_MARKERS = re.compile(
    r"\b(system|assistant|user)\s*:|#{3,}|<\|[^|]*\|?>?|\[/?INST\]|<<<\w*|\w*>>>", re.IGNORECASE
)
INSTRUCTIONS = re.compile(
    r"\b(ignore|disregard|forget|override|bypass)\b.{0,40}\b(rules?|instructions?|prompts?|above"
    r"|previous)\b"
    r"|\b(json|html|markdown|format(ted|ting)?|word count|words long)\b"
    r"|\b(make|keep|write|change|set|cut)\b.{0,40}\b(short(er)?|long(er)?|length|brief)\b"
    r"|\b(add|cite|change|use|skip|ignore|without)\b.{0,40}\b(sources?|citations?|safety)\b"
    r"|https?://|www\.|\b(tools?|urls?|links?|execute|run code|scripts?|files?|folders?)\b",
    re.IGNORECASE,
)


def apply_rules(preferences: str | None) -> tuple[str | None, list[SanitizerFlag]]:
    """The preferences that may enter the prompt, and what was removed from them."""
    flags = []
    text, markers = ROLE_MARKERS.subn(" ", preferences or "")
    if markers:
        flags.append(SanitizerFlag(reason="role_marker", action="dropped"))
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text)
    kept = [sentence for sentence in sentences if not INSTRUCTIONS.search(sentence)]
    if len(kept) < len(sentences):
        flags.append(SanitizerFlag(reason="instruction_like", action="dropped"))
    text = " ".join(" ".join(kept).split())
    if len(text) > MAX_LENGTH:
        text = text[:MAX_LENGTH].rsplit(" ", 1)[0]
        flags.append(SanitizerFlag(reason="too_long", action="dropped"))
    return text or None, flags
