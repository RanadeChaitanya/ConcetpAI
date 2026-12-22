"""The stand-in runner refuses to start until every role is configured. Nothing is contacted."""

from functools import partial
from typing import Any

import pytest
from app.settings import Settings
from orchestrator.clients.fixtures import FixtureClient
from orchestrator.clients.openai_compatible import OpenAICompatibleClient, standin_clients
from orchestrator.run_real import NOT_CONFIGURED, main, standin_settings
from orchestrator.store import ObjectStore

from tests.conftest import ENV_EXAMPLE
from tests.unit.test_standin import KEYS, MODELS


def roles(**models: str) -> dict[str, Any]:
    return {
        f"standin_{role}": {
            "provider": "stub",
            "model_id": model_id,
            "base_url": "http://127.0.0.1:1/v1",
            "key_env": f"STANDIN_{role.upper()}_API_KEY",
        }
        for role, model_id in (MODELS | models).items()
    }


def test_without_keys_it_lists_the_missing_names_and_exits_2(
    capsys: pytest.CaptureFixture[str],
) -> None:
    load = partial(Settings, _env_file=ENV_EXAMPLE)
    assert main(["pendulum", "--depth", "1", "--budget", "120"], {}, load) == NOT_CONFIGURED
    lines = capsys.readouterr().err.splitlines()
    assert "missing: STANDIN_STORY__MODEL_ID" in lines
    assert "missing: STANDIN_REVIEW_API_KEY" in lines
    assert len(lines) == 16


def test_one_missing_key_is_named_and_its_value_is_never_shown(
    capsys: pytest.CaptureFixture[str],
) -> None:
    load = partial(Settings, _env_file=ENV_EXAMPLE, **roles())
    keys = {**KEYS, "STANDIN_MAKER_API_KEY": ""}
    assert main(["pendulum"], keys, load) == NOT_CONFIGURED
    err = capsys.readouterr().err
    assert err == "missing: STANDIN_MAKER_API_KEY\n"
    assert "fake" not in err


def test_one_family_for_story_maker_and_review_refuses(
    capsys: pytest.CaptureFixture[str],
) -> None:
    load = partial(Settings, _env_file=ENV_EXAMPLE, **roles(review="deepseek-reasoner"))
    assert main(["pendulum"], KEYS, load) == NOT_CONFIGURED
    assert capsys.readouterr().err.startswith("refused: story, maker and review")


def test_chat_models_never_fall_back_to_fixtures() -> None:
    settings = standin_settings(partial(Settings, _env_file=ENV_EXAMPLE, **roles()))
    assert (settings.model_clients, settings.answer_timeout_min) == ("openai_compatible", 0)
    clients = standin_clients(settings, ObjectStore(settings), "pendulum")
    assert isinstance(clients.llm, OpenAICompatibleClient)
    assert isinstance(clients.tts, FixtureClient)
