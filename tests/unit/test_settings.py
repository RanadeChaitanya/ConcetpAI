from pathlib import Path

import pytest
from app.settings import Settings, model_family
from pydantic import ValidationError

ENV_EXAMPLE = Path(__file__).parents[2] / ".env.example"


def load(**overrides: object) -> Settings:
    return Settings(_env_file=ENV_EXAMPLE, **overrides)


def test_env_example_covers_every_setting_and_matches_defaults() -> None:
    names = {
        line.split("=", 1)[0].lower()
        for line in ENV_EXAMPLE.read_text().splitlines()
        if "=" in line and not line.startswith("#")
    }
    assert set(Settings.model_fields) <= names
    settings = load()
    for name, field in Settings.model_fields.items():
        if not field.is_required():
            assert getattr(settings, name) == field.default, name


def test_same_family_for_two_roles_refuses_to_start() -> None:
    with pytest.raises(ValidationError, match="different model families"):
        load(model_maker_id="deepseek-ai/DeepSeek-Coder-V2")


def test_family_check_cannot_be_disabled() -> None:
    with pytest.raises(ValidationError, match="cannot be disabled"):
        load(family_required_distinct=False)


@pytest.mark.parametrize("repo_id", ["acme/unknown-7b", "deepseek-ai/DeepSeek-R1-Distill-Qwen-32B"])
def test_unknown_or_mixed_family_is_refused(repo_id: str) -> None:
    with pytest.raises(ValueError, match="single model family"):
        model_family(repo_id)
