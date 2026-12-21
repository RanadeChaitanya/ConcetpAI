"""Real clients. One that is not built yet fails instead of pretending to work."""

from app.settings import Settings

from orchestrator.clients.base import Clients, ModelReply, ModelRequest, NotConfigured
from orchestrator.clients.llm import LlmClient


class SearchClient:
    def call(self, request: ModelRequest) -> ModelReply:
        raise NotConfigured("web search is built in Phase 5")


class SandboxClient:
    def call(self, request: ModelRequest) -> ModelReply:
        raise NotConfigured("the simulation sandbox is built in Phase 7")


class TtsClient:
    def call(self, request: ModelRequest) -> ModelReply:
        raise NotConfigured("speech synthesis is built in Phase 8")


class AlignClient:
    def call(self, request: ModelRequest) -> ModelReply:
        raise NotConfigured("alignment is built in Phase 8")


class ImageClient:
    def call(self, request: ModelRequest) -> ModelReply:
        raise NotConfigured("image generation is built in Phase 9")


class MermaidClient:
    def call(self, request: ModelRequest) -> ModelReply:
        raise NotConfigured("diagram validation is built in Phase 9")


def real_clients(settings: Settings) -> Clients:
    return Clients(
        llm=LlmClient(settings),
        tts=TtsClient(),
        align=AlignClient(),
        image=ImageClient(),
        sandbox=SandboxClient(),
        mermaid=MermaidClient(),
        search=SearchClient(),
    )
