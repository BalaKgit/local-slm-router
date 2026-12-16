"""FastAPI OpenAI-compatible gateway."""

from __future__ import annotations

import time
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse

from local_slm_router.backends.base import get_backend
from local_slm_router.config import AppSettings, RoutingPolicy
from local_slm_router.dashboard import DASHBOARD_HTML
from local_slm_router.models import ChatCompletionRequest, ModelCard, ModelsListResponse
from local_slm_router.router import RoutingClassifier
from local_slm_router.telemetry import telemetry
from local_slm_router.tokens import flatten_messages


def router_response_headers(decision) -> dict[str, str]:
    return {
        "X-Router-Target": decision.target_tier.value,
        "X-Router-Model": decision.model_id,
        "X-Router-Reason": decision.reason_code.value,
        "X-Estimated-Savings-USD": f"{decision.estimated_savings_usd:.6f}",
    }


def create_app(
    settings: AppSettings | None = None,
    policy: RoutingPolicy | None = None,
) -> FastAPI:
    settings = settings or AppSettings()
    policy = policy or RoutingPolicy.load()
    classifier = RoutingClassifier(policy)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.settings = settings
        app.state.policy = policy
        app.state.classifier = classifier
        app.state.backend = get_backend(settings, policy)
        yield
        backend = app.state.backend
        if hasattr(backend, "aclose"):
            await backend.aclose()

    app = FastAPI(title="local-slm-router", version="0.1.0", lifespan=lifespan)

    @app.get("/", response_class=HTMLResponse)
    async def dashboard() -> str:
        return DASHBOARD_HTML

    @app.get("/api/telemetry")
    async def api_telemetry() -> dict[str, Any]:
        return telemetry.snapshot()

    @app.get("/v1/models")
    async def list_models() -> ModelsListResponse:
        local = str(policy.get("models", "local", "default", default="qwen2.5:7b"))
        cloud = str(policy.get("models", "cloud", "default", default="gpt-4o-mini"))
        now = int(time.time())
        return ModelsListResponse(
            data=[
                ModelCard(id="auto", created=now, owned_by="router"),
                ModelCard(id=local, created=now, owned_by="ollama"),
                ModelCard(id=cloud, created=now, owned_by="cloud"),
            ]
        )

    @app.post("/v1/chat/completions")
    async def chat_completions(request: Request, body: ChatCompletionRequest):
        classifier_local: RoutingClassifier = request.app.state.classifier
        backend = request.app.state.backend
        max_out = body.max_tokens or 256
        decision = classifier_local.classify(body.messages, max_output_tokens=max_out)
        headers = router_response_headers(decision)
        preview = flatten_messages(body.messages)[:120]

        if body.stream:

            async def sse_gen():
                start = time.perf_counter()
                pt, ct = 0, 0
                async for chunk in backend.stream(body, decision):
                    if chunk == "[DONE]":
                        yield "data: [DONE]\n\n"
                        break
                    yield f"data: {chunk}\n\n"
                latency = (time.perf_counter() - start) * 1000
                text = flatten_messages(body.messages)
                from local_slm_router.tokens import estimate_tokens

                pt = estimate_tokens(text)
                ct = max_out // 2
                telemetry.record(decision, latency, pt, ct, preview)

            return StreamingResponse(
                sse_gen(),
                media_type="text/event-stream",
                headers=headers,
            )

        start = time.perf_counter()
        result = await backend.complete(body, decision)
        latency = (time.perf_counter() - start) * 1000
        usage = result.get("usage", {})
        telemetry.record(
            decision,
            latency,
            int(usage.get("prompt_tokens", 0)),
            int(usage.get("completion_tokens", 0)),
            preview,
        )
        return JSONResponse(content=result, headers=headers)

    return app


app = create_app()