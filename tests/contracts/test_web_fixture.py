"""The package the player is tested with is a valid ConceptPackage and matches its generator."""

import json
import sys
from pathlib import Path

from contracts.models.package import ConceptPackage

ROOT = Path(__file__).parents[2]
FIXTURE = ROOT / "apps" / "web" / "src" / "player" / "pendulum.package.json"


def test_the_player_fixture_is_a_valid_package_built_from_the_pendulum_fixtures() -> None:
    sys.path.insert(0, str(ROOT / "evals" / "fixtures" / "pendulum"))
    try:
        from make_package import build  # type: ignore[import-not-found]
    finally:
        sys.path.pop(0)
    saved = json.loads(FIXTURE.read_text(encoding="utf-8"))
    ConceptPackage.model_validate(saved)
    assert saved == build()
