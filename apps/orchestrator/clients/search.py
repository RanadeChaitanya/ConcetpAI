"""Web search through SearXNG only (spec 6.3). Used by R2 when the concept is fact-sensitive."""

import json

import httpx

from orchestrator.clients.base import ModelReply, ModelRequest, NotConfigured, TransientError

SNIPPET_MAX = 300
TIMEOUT_S = 15


class SearxngClient:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")

    def call(self, request: ModelRequest) -> ModelReply:
        query, limit = request.input["query"], request.input.get("max_results", 5)
        try:
            response = httpx.get(
                f"{self.base_url}/search",
                params={"q": query, "format": "json"},
                timeout=TIMEOUT_S,
            )
        except httpx.TransportError as error:
            raise TransientError(type(error).__name__) from error
        if response.status_code >= 500 or response.status_code == 429:
            raise TransientError(str(response.status_code))
        if response.status_code != 200:
            # SearXNG answers 403 when its JSON format is not enabled in settings.yml.
            raise NotConfigured(f"searxng answered {response.status_code}")
        results = [
            {
                "url": str(item.get("url", "")),
                "title": str(item.get("title", "")),
                # The reviewer paraphrases these; code keeps them short (spec 6.3).
                "snippet": str(item.get("content") or "")[:SNIPPET_MAX],
                "published": item.get("publishedDate") or None,
            }
            for item in response.json().get("results", [])[:limit]
            if item.get("url")
        ]
        return ModelReply(text=json.dumps({"results": results}), model_version="searxng")
