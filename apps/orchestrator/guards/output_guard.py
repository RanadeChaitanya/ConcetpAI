"""Checks on generated output (spec 13.3). No model is called here."""

from typing import Protocol

from app.settings import Settings

from orchestrator.clients.base import NotConfigured

# A test image carries this, for example in a PNG text chunk, to be flagged by the fixture.
FIXTURE_MARK = b"fixture-nsfw"


class ImageClassifier(Protocol):
    def unsafe(self, image: bytes) -> bool: ...


class FixtureImageClassifier:
    def unsafe(self, image: bytes) -> bool:
        return FIXTURE_MARK in image


class RealImageClassifier:
    def unsafe(self, image: bytes) -> bool:
        raise NotConfigured("the image safety classifier is built in Phase 9")


def image_classifier(settings: Settings) -> ImageClassifier:
    if settings.model_clients == "real":
        return RealImageClassifier()
    return FixtureImageClassifier()
