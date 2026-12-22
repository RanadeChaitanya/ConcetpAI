import pytest
from contracts.models.simulation import SimClaimsInput
from orchestrator.guards.isolation import (
    IsolationViolation,
    comparator_input,
    review_phase1_input,
    review_phase2_input,
)
from pydantic import ValidationError

from tests.contracts.samples import SAMPLES

PHASE1 = SAMPLES["ReviewPhase1Input"]
PHASE2 = SAMPLES["ReviewPhase2Input"]
COMPARATOR = SAMPLES["ComparatorInput"]


def test_clean_inputs_pass() -> None:
    review_phase1_input(PHASE1)
    review_phase2_input(PHASE2)
    comparator_input(COMPARATOR)


def test_phase1_rejects_narration() -> None:
    with pytest.raises(ValidationError):
        review_phase1_input({**PHASE1, "narration": "text"})
    with pytest.raises(ValidationError):
        review_phase1_input({**PHASE1, "equations": [{**PHASE1["equations"][0], "narration": "t"}]})


@pytest.mark.parametrize("field", ["latex", "prompt_text", "story"])
def test_comparator_rejects_any_other_field(field: str) -> None:
    with pytest.raises(ValidationError):
        comparator_input({**COMPARATOR, field: "text"})


@pytest.mark.parametrize(
    "latex", [r"\frac{a}{b}", r"\sum x", r"\int f", r"\alpha", "x^{2}", "v_{0}", "x^2", "v_0"]
)
def test_phase2_stops_on_latex(latex: str) -> None:
    item = {"segment_id": "seg-001", "narration": f"The value {latex} grows."}
    with pytest.raises(IsolationViolation, match=r"narration_segments\[0\].narration") as error:
        review_phase2_input({**PHASE2, "narration_segments": [item]})
    assert latex not in str(error.value)


def test_phase2_scans_nested_fields() -> None:
    entry = {**PHASE2["glossary_context"][0], "aliases": [r"\vec{p}"]}
    with pytest.raises(IsolationViolation):
        review_phase2_input({**PHASE2, "glossary_context": [entry]})


@pytest.mark.parametrize("text", ["snake_case words", "one and/or two", "a 50% rise - fast"])
def test_phase2_allows_plain_text(text: str) -> None:
    item = {"segment_id": "seg-001", "narration": text}
    review_phase2_input({**PHASE2, "narration_segments": [item]})


def test_claims_input_refuses_source_code() -> None:
    sample = SAMPLES["SimClaimsInput"]
    SimClaimsInput.model_validate(sample)
    with pytest.raises(ValidationError):
        SimClaimsInput.model_validate({**sample, "html": "<html></html>"})


def test_comparator_takes_exactly_its_three_fields() -> None:
    assert set(comparator_input(COMPARATOR).model_dump()) == {
        "segment_id",
        "restatement",
        "narration_excerpt",
    }
    for field in COMPARATOR:
        with pytest.raises(ValidationError):
            comparator_input({key: value for key, value in COMPARATOR.items() if key != field})


def test_phase1_rejects_any_extra_field() -> None:
    for extra in ("title", "intuition_map", "story"):
        with pytest.raises(ValidationError):
            review_phase1_input({**PHASE1, extra: "text"})
