"""Live Ollama (local) and OpenAI-compatible cloud backends."""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import AsyncIterator
from typing import Any

import httpx

from local_slm_router.config import AppSettings, RoutingPolicy
from local_slm_router.models import ChatCompletionRequest, RoutingDecision, RoutingTier
from local_slm_router.tokens import estimate_tokens, flatten_messages, message_text_content


class LiveBackend:
    def __init__(self, settings: AppSettings, policy: RoutingPolicy) -> None:
        self.settings = settings
        self.policy = policy
        self._client = httpx.AsyncClient(timeout=120.0)

    async def aclose(self) -> None:
        await self._client.aclose()

    def _messages_openai(self, request: ChatCompletionRequest) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for m in request.messages:
            content = m.content
            if isinstance(content, list):
                content = message_text_content(content)
            out.append({"role": m.role, "content": content or ""})
        return out

    async def complete(
        self,
        request: ChatCompletionRequest,
        decision: RoutingDecision,
    ) -> dict[str, Any]:
        if decision.target_tier == RoutingTier.LOCAL:
            return await self._ollama_complete(request, decision)
        return await self._cloud_complete(request, decision)

    async def stream(
        self,
        request: ChatCompletionRequest,
        decision: RoutingDecision,
    ) -> AsyncIterator[str]:
        if decision.target_tier == RoutingTier.LOCAL:
            async for line in self._ollama_stream(request, decision):
                yield line
        else:
            async for line in self._cloud_stream(request, decision):
                yield line

    async def _ollama_complete(
        self, request: ChatCompletionRequest, decision: RoutingDecision
    ) -> dict[str, Any]:
        url = f"{self.settings.ollama_base_url.rstrip('/')}/api/chat"
        payload = {
            "model": decision.model_id,
            "messages": self._messages_openai(request),
            "stream": False,
        }
        if request.temperature is not None:
            payload["options"] = {"temperature": request.temperature}
        resp = await self._client.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()
        content = data.get("message", {}).get("content", "")
        text = flatten_messages(request.messages)
        pt = estimate_tokens(text)
        ct = estimate_tokens(content)
        return {
            "id": f"chatcmpl-ollama-{uuid.uuid4().hex[:12]}",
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
                "prompt_tokens": pt,
                "completion_tokens": ct,
                "total_tokens": pt + ct,
            },
        }

    async def _ollama_stream(
        self, request: ChatCompletionRequest, decision: RoutingDecision
    ) -> AsyncIterator[str]:
        url = f"{self.settings.ollama_base_url.rstrip('/')}/api/chat"
        payload = {
            "model": decision.model_id,
            "messages": self._messages_openai(request),
            "stream": True,
        }
        cid = f"chatcmpl-ollama-{uuid.uuid4().hex[:12]}"
        created = int(time.time())
        async with self._client.stream("POST", url, json=payload) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line:
                    continue
                data = json.loads(line)
                chunk_content = data.get("message", {}).get("content", "")
                if not chunk_content:
                    continue
                chunk = {
                    "id": cid,
                    "object": "chat.completion.chunk",
                    "created": created,
                    "model": decision.model_id,
                    "choices": [
                        {
                            "index": 0,
                            "delta": {"content": chunk_content},
                            "finish_reason": None,
                        }
                    ],
                }
                yield json.dumps(chunk)
        yield json.dumps(
            {
                "id": cid,
                "object": "chat.completion.chunk",
                "created": created,
                "model": decision.model_id,
                "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
            }
        )

    async def _cloud_complete(
        self, request: ChatCompletionRequest, decision: RoutingDecision
    ) -> dict[str, Any]:
        if not self.settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY required for cloud routing in live mode")
        url = f"{self.settings.openai_base_url.rstrip('/')}/chat/completions"
        body: dict[str, Any] = {
            "model": decision.model_id,
            "messages": self._messages_openai(request),
            "stream": False,
        }
        if request.temperature is not None:
            body["temperature"] = request.temperature
        if request.max_tokens is not None:
            body["max_tokens"] = request.max_tokens
        headers = {"Authorization": f"Bearer {self.settings.openai_api_key}"}
        resp = await self._client.post(url, json=body, headers=headers)
        resp.raise_for_status()
        return resp.json()

    async def _cloud_stream(
        self, request: ChatCompletionRequest, decision: RoutingDecision
    ) -> AsyncIterator[str]:
        if not self.settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY required for cloud routing in live mode")
        url = f"{self.settings.openai_base_url.rstrip('/')}/chat/completions"
        body: dict[str, Any] = {
            "model": decision.model_id,
            "messages": self._messages_openai(request),
            "stream": True,
        }
        headers = {"Authorization": f"Bearer {self.settings.openai_api_key}"}
        async with self._client.stream("POST", url, json=body, headers=headers) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line or not line.startswith("data: "):
                    continue
                payload = line[6:].strip()
                if payload == "[DONE]":
                    yield "[DONE]"
                    return
                yield payload