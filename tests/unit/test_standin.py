"""The checks that refuse to start a stand-in run. Only names are checked, with fake values."""

from typing import Any

import pytest
from app.settings import Settings
from orchestrator.clients.base import NotConfigured
from orchestrator.standin import check, require, standin_family

from tests.conftest import ENV_EXAMPLE

MODELS = {
    "story": "deepseek-chat",
    "maker": "Qwen/Qwen3-Coder-30B",
    "review": "mistral-large-latest",
    "small": "mistral-small-latest",
}
KEYS = {f"STANDIN_{role.upper()}_API_KEY": "fake" for role in MODELS}


def configured(**models: str) -> Settings:
    values: dict[str, Any] = {
        f"standin_{role}": {
            "provider": "stub",
            "model_id": model_id,
            "base_url": "http://127.0.0.1:1/v1",
            "key_env": f"STANDIN_{role.upper()}_API_KEY",
        }
        for role, model_id in (MODELS | models).items()
    }
    return Settings(_env_file=ENV_EXAMPLE, model_clients="openai_compatible", **values)


@pytest.mark.parametrize(
    ("model_id", "family"),
    [
        ("deepseek-chat", "deepseek"),
        ("deepseek-ai/DeepSeek-V3", "deepseek"),
        ("Qwen/Qwen3-Coder-30B", "qwen"),
        ("qwen-max", "qwen"),
        ("mistral-large-latest", "mistral"),
        ("meta-llama/Llama-3.3-70B", "llama"),
        ("", ""),
    ],
)
def test_family_is_the_model_name_prefix(model_id: str, family: str) -> None:
    assert standin_family(model_id) == family


def test_a_configured_run_may_start() -> None:
    assert check(configured(), KEYS).ok
    require(configured(), KEYS)


def test_the_defaults_refuse_with_every_missing_name() -> None:
    result = check(Settings(_env_file=ENV_EXAMPLE), {})
    assert len(result.missing) == 4 * 4
    assert "STANDIN_STORY__MODEL_ID" in result.missing
    assert "STANDIN_REVIEW_API_KEY" in result.missing
    with pytest.raises(NotConfigured, match="STANDIN_MAKER__MODEL_ID is not set"):
        require(Settings(_env_file=ENV_EXAMPLE), {})


def test_a_missing_model_id_is_named() -> None:
    result = check(configured(maker=""), KEYS)
    assert result.missing == ["STANDIN_MAKER__MODEL_ID"]


def test_a_missing_key_is_named_without_any_value() -> None:
    keys = {**KEYS, "STANDIN_SMALL_API_KEY": ""}
    with pytest.raises(NotConfigured) as error:
        require(configured(), keys)
    assert str(error.value) == "STANDIN_SMALL_API_KEY is not set"
    assert "fake" not in str(error.value)


def test_story_maker_and_review_of_one_family_refuse_to_start() -> None:
    result = check(configured(maker="deepseek-coder"), KEYS)
    assert result.missing == []
    assert result.refusals == [
        "story, maker and review must be different families: "
        "{'story': 'deepseek', 'maker': 'deepseek', 'review': 'mistral'}"
    ]
    with pytest.raises(NotConfigured, match="different families"):
        require(configured(maker="deepseek-coder"), KEYS)


def test_small_may_share_a_family() -> None:
    assert check(configured(small="deepseek-chat"), KEYS).ok
