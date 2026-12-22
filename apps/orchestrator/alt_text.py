"""Alt text for visuals (spec 5.10 and 16.7). Equation images carry the spoken LaTeX."""

import re

INNER = r"\{([^{}]*)\}"
STEPS = [
    (re.compile(r"\\frac" + INNER + INNER), r" \1 over \2 "),
    (re.compile(r"\\sqrt" + INNER), r" the square root of \1 "),
    (re.compile(r"\^(2|\{2\})"), " squared "),
    (re.compile(r"\^" + INNER), r" to the power of \1 "),
    (re.compile(r"\^(\S)"), r" to the power of \1 "),
    (re.compile(r"_" + INNER), r" sub \1 "),
    (re.compile(r"_(\S)"), r" sub \1 "),
]
COMMANDS = {
    "cdot": "times",
    "times": "times",
    "approx": "is about",
    "neq": "is not equal to",
    "le": "is at most",
    "leq": "is at most",
    "ge": "is at least",
    "geq": "is at least",
    "infty": "infinity",
    "left": "",
    "right": "",
}
SYMBOLS = {"=": "equals", "+": "plus", "-": "minus", "/": "over", "<": "is less than"}
SYMBOLS |= {">": "is greater than", "(": "", ")": "", "{": "", "}": "", ",": ","}


def spoken_latex(latex: str) -> str:
    """How the equation is read aloud, for example `T equals 2 pi the square root of L over g`."""
    # shortcut: covers fractions, roots, powers, indices and named symbols, not matrices or cases.
    text = latex
    for _ in range(20):  # innermost groups first, until nothing changes
        before = text
        for pattern, words in STEPS:
            text = pattern.sub(words, text)
        if text == before:
            break
    text = re.sub(r"\\([A-Za-z]+)", lambda m: f" {COMMANDS.get(m[1], m[1])} ", text)
    text = "".join(f" {SYMBOLS[c]} " if c in SYMBOLS else c for c in text)
    return " ".join(text.replace("\\", " ").split()).replace(" ,", ",")


def equation_alt_text(alt_text: str, latex: str) -> str:
    """The storyteller's alt text, followed by the spoken reading unless it is already there."""
    reading = spoken_latex(latex)
    if reading.casefold() in alt_text.casefold():
        return alt_text
    return f"{alt_text.strip().rstrip('.')}. Read aloud: {reading}.".removeprefix(". ")
