"""Zero-dependency offline simulation backend."""

from __future__ import annotations

import asyncio
import json
import random
import time
import uuid
from collections.abc import AsyncIterator
from typing import Any

from local_slm_router.config import RoutingPolicy
from local_slm_router.models import (
    ChatCompletionRequest,
    RoutingDecision,
    RoutingTier,
)
from local_slm_router.tokens import estimate_tokens, flatten_messages


class MockBackend:
    def __init__(self, policy: RoutingPolicy) -> None:
        self.policy = policy
        self._rng = random.Random(42)

    def _latency_ms(self, tier: RoutingTier) -> float:
        lat = self.policy.get("latency_simulation_ms", "mock", default={}) or {}
        if tier == RoutingTier.LOCAL:
            base = float(lat.get("local_p50", 120))
            jitter = self._rng.uniform(0.8, 1.2)
            return base * jitter
        base = float(lat.get("cloud_p50", 450))
        jitter = self._rng.uniform(0.9, 1.4)
        return base * jitter

    def _mock_content(self, request: ChatCompletionRequest, decision: RoutingDecision) -> str:
        prefix = (
            f"[mock-{decision.target_tier.value}] "
            f"Routed via {decision.reason_code.value}: "
        )
        last_user = ""
        for m in reversed(request.messages):
            if m.role == "user":
                from local_slm_router.tokens import message_text_content

                last_user = message_text_content(m.content)[:200]
                break
        return (
            prefix
            + "Simulated response. "
            + (f"Echo: {last_user}" if last_user else "No user message.")
        )

    async def complete(
        self,
        request: ChatCompletionRequest,
        decision: RoutingDecision,
    ) -> dict[str, Any]:
        delay = self._latency_ms(decision.target_tier) / 1000.0
        await asyncio.sleep(delay)
        text = flatten_messages(request.messages)
        prompt_tokens = estimate_tokens(text)
        content = self._mock_content(request, decision)
        completion_tokens = estimate_tokens(content)
        return {
            "id": f"chatcmpl-mock-{uuid.uuid4().hex[:12]}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": decision.model_id,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": content},
                    "finish_reason": "stop",
                }
            ],
            "usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": prompt_tokens + completion_tokens,
            },
        }

    async def stream(
        self,
        request: ChatCompletionRequest,
        decision: RoutingDecision,
    ) -> AsyncIterator[str]:
        delay = self._latency_ms(decision.target_tier) / 1000.0
        await asyncio.sleep(min(delay, 0.05))
        content = self._mock_content(request, decision)
        cid = f"chatcmpl-mock-{uuid.uuid4().hex[:12]}"
        created = int(time.time())
        words = content.split(" ")
        for i, word in enumerate(words):
            chunk = {
                "id": cid,
                "object": "chat.completion.chunk",
                "created": created,
                "model": decision.model_id,
                "choices": [
                    {
                        "index": 0,
                        "delta": {"content": word + (" " if i < len(words) - 1 else "")},
                        "finish_reason": None,
                    }
                ],
            }
            yield json.dumps(chunk)
            await asyncio.sleep(0.01)
        final = {
            "id": cid,
            "object": "chat.completion.chunk",
            "created": created,
            "model": decision.model_id,
            "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
        }
        yield json.dumps(final)