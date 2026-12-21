import json

import pytest
from contracts.export import SCHEMAS, snapshots
from contracts.models import ALL_MODELS
from contracts.models.api import ApiError
from pydantic import ValidationError

from tests.contracts.samples import SAMPLES

ERROR_CODES = (
    "invalid_request",
    "unauthorized",
    "not_found",
    "not_ready",
    "conflict",
    "rate_limited",
    "unsafe_content",
    "run_failed",
    "internal",
)


def test_every_contract_has_a_sample() -> None:
    assert SAMPLES.keys() == ALL_MODELS.keys()


@pytest.mark.parametrize("name", ALL_MODELS)
def test_round_trip(name: str) -> None:
    sample = SAMPLES[name]
    parsed = ALL_MODELS[name].model_validate_json(json.dumps(sample))
    assert json.loads(parsed.model_dump_json()) == sample


@pytest.mark.parametrize("code", ERROR_CODES)
def test_every_error_code_round_trips(code: str) -> None:
    sample = {"error": {**SAMPLES["ApiErrorBody"], "code": code}}
    assert json.loads(ApiError.model_validate_json(json.dumps(sample)).model_dump_json()) == sample


@pytest.mark.parametrize("name", ALL_MODELS)
def test_unexpected_field_is_rejected(name: str) -> None:
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        ALL_MODELS[name].model_validate({**SAMPLES[name], "unexpected": 1})


def test_schema_snapshots_are_current() -> None:
    committed = {path.name: path.read_text(encoding="utf-8") for path in SCHEMAS.glob("*.json")}
    assert committed == snapshots(), "contracts changed: bump VERSION and run `make contracts`"
