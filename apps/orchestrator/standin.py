"""Checks that refuse to start a stand-in run: missing settings or keys, and the family rule."""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field

from app.settings import STANDIN_ROLES, Settings

from orchestrator.clients.base import NotConfigured

DISTINCT_ROLES = ("story", "maker", "review")


def standin_family(model_id: str) -> str:
    """The leading letters of the model name: `deepseek-chat` and `Qwen/Qwen3-Coder` -> `deepseek`,
    `qwen`. Hosted ids carry no repo owner we can trust, so the name prefix is the family."""
    match = re.match(r"[a-z]+", model_id.rsplit("/", 1)[-1].lower())
    return match.group() if match else ""


@dataclass
class Check:
    missing: list[str] = field(default_factory=list)  # variable names only, never values
    refusals: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.missing and not self.refusals


def check(settings: Settings, environ: Mapping[str, str]) -> Check:
    result = Check()
    for role in STANDIN_ROLES:
        model, prefix = settings.standin(role), f"STANDIN_{role.upper()}__"
        if model.provider in ("", "fixtures"):
            result.missing.append(f"{prefix}PROVIDER")
        if not model.model_id:
            result.missing.append(f"{prefix}MODEL_ID")
        if not model.base_url:
            result.missing.append(f"{prefix}BASE_URL")
        if not model.key_env:
            result.missing.append(f"{prefix}KEY_ENV")
        elif not environ.get(model.key_env):
            result.missing.append(model.key_env)
    families = {role: standin_family(settings.standin(role).model_id) for role in DISTINCT_ROLES}
    if all(families.values()) and len(set(families.values())) != len(families):
        result.refusals.append(f"story, maker and review must be different families: {families}")
    return result


def require(settings: Settings, environ: Mapping[str, str]) -> None:
    """Refuse to start. The message names variables, never their values."""
    result = check(settings, environ)
    if not result.ok:
        raise NotConfigured(
            "; ".join([*(f"{n} is not set" for n in result.missing), *result.refusals])
        )
