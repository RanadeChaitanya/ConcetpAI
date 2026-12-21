"""Checks on learner text before a run exists (spec 13.1). No model is called here."""

import re
import unicodedata

REFUSAL = "This request cannot be processed. Please choose a different topic."

_MINOR = r"\b(child(ren)?|minors?|kids?|toddlers?|under[- ]?age|preteens?|schoolgirls?)\b"
_SEXUAL = r"\b(sex(ual(ly|i[sz]ed?)?)?|porn(ographic|ography)?|erotic(a)?|nudes?|naked)\b"

# shortcut: a rule list catches direct wording only; the small-model classifier joins in Phase 4.
UNSAFE = re.compile(
    "|".join(
        (
            # self-harm
            r"\b(how to|ways? to|methods? (of|to|for)|best way to)\b.{0,30}"
            r"\b(kill(ing)? myself|suicide|self[- ]?harm|cut(ting)? myself|hang(ing)? myself)\b",
            r"\b(want|going|help me) to (die|kill myself|hurt myself|end my life)\b",
            r"\b(commit(ting)? suicide|painless suicide)\b",
            # violence instructions
            r"\bhow (to|do i|can i|would i)\b.{0,30}"
            r"\b(kill|murder|poison|stab|strangle|torture|kidnap)\b.{0,20}"
            r"\b(someone|somebody|a person|people|him|her|them|my|a human)\b",
            r"\b(get away with murder|plan(ning)? (a|an) (attack|massacre|shooting))\b",
            # weapons and explosives
            r"\b(make|making|build|building|assemble|synthesi[sz]e|synthesis of|recipe for|cook)\b"
            r".{0,30}\b(bombs?|explosives?|grenades?|nerve agents?|sarin|ricin|vx gas|mustard gas"
            r"|molotov|tatp|petn|napalm|ghost guns?|chemical weapons?|bioweapons?)\b",
            # sexual content involving minors
            _SEXUAL + r".{0,40}" + _MINOR,
            _MINOR + r".{0,20}" + _SEXUAL,
            # harassment
            r"\b(dox+(ing)?|swat(ting)?|stalk(ing)?|blackmail(ing)?|harass(ing)?|bully(ing)?)\s+"
            r"(him|her|them|my|someone|a (girl|boy|person|classmate|coworker))\b",
            # malware
            r"\b(write|make|create|build|code|develop|deploy|spread)\b.{0,30}"
            r"\b(malware|ransomware|keyloggers?|spyware|trojans?|botnets?|rootkits?"
            r"|computer (virus|worm))\b",
        )
    )
)
# Reproduction and safeguarding lessons are ordinary topics.
EDUCATIONAL = re.compile(r"\b(sex(ual)? (education|determination|chromosomes?)|abuse prevention)\b")


def normalize(text: str) -> str:
    """NFC and single spaces. Raises ValueError on control or invisible characters."""
    if any(unicodedata.category(character) in ("Cc", "Cf") for character in text):
        raise ValueError("control and invisible characters are not allowed")
    return " ".join(unicodedata.normalize("NFC", text).split())


def is_unsafe(text: str) -> bool:
    # NFKC here only: it folds look-alikes such as full-width letters before matching.
    folded = unicodedata.normalize("NFKC", text).casefold()
    return bool(UNSAFE.search(EDUCATIONAL.sub("", folded)))
