"""Backend protocol and factory."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from typing import Any

from local_slm_router.config import AppSettings, RoutingPolicy
from local_slm_router.models import ChatCompletionRequest, RoutingDecision


class InferenceBackend(ABC):
    @abstractmethod
    async def complete(
        self,
        request: ChatCompletionRequest,
        decision: RoutingDecision,
    ) -> dict[str, Any]:
        """Return OpenAI-shaped chat.completion dict."""

    @abstractmethod
    async def stream(
        self,
        request: ChatCompletionRequest,
        decision: RoutingDecision,
    ) -> AsyncIterator[str]:
        """Yield SSE data lines (without leading 'data: ')."""


def get_backend(settings: AppSettings, policy: RoutingPolicy) -> InferenceBackend:
    mode = settings.resolved_mode()
    if mode == "mock":
        from local_slm_router.backends.mock import MockBackend

        return MockBackend(policy)
    from local_slm_router.backends.live import LiveBackend

    return LiveBackend(settings, policy)