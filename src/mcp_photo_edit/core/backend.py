"""Renderer-neutral backend interface."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from .models import RenderCapabilities, RenderRequest, ServiceResponse


@runtime_checkable
class EditBackend(Protocol):
    """Synchronous render boundary implemented by local and remote backends."""

    def capabilities(self) -> RenderCapabilities:
        """Return the backend's supported render capabilities."""

        ...

    def execute(self, request: RenderRequest) -> ServiceResponse:
        """Execute one typed render request."""

        ...
