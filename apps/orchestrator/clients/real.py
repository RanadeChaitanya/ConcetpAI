"""Real clients. None is built yet: calling one fails instead of pretending to work."""

from orchestrator.clients.base import Client, Clients, ModelReply, ModelRequest, NotConfigured


class LlmClient:
    def call(self, request: ModelRequest) -> ModelReply:
        raise NotConfigured("the LLM client is built in Phase 4")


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


def real_clients() -> Clients:
    llm: Client = LlmClient()
    return Clients(
        llm=llm,
        tts=TtsClient(),
        align=AlignClient(),
        image=ImageClient(),
        sandbox=SandboxClient(),
        mermaid=MermaidClient(),
        search=SearchClient(),
    )
