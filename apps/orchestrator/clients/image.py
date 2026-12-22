"""image_generate (spec 5.10 and 6.6): a VisualRequest in, a VisualResult out.

The fixture implementation is the FixtureClient with `image*.json` and the PNG files it names.
"""

from orchestrator.clients.base import ModelReply, ModelRequest, NotConfigured


class ImageClient:
    """The FLUX worker. It needs a GPU, so it is not built before Phase 9 has one."""

    def call(self, request: ModelRequest) -> ModelReply:
        raise NotConfigured("image generation is built in Phase 9")
