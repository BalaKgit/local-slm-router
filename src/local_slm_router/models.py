"""Shared Pydantic models for routing and OpenAI-compatible API."""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field


class RoutingTier(StrEnum):
    LOCAL = "local"
    CLOUD = "cloud"


class ReasonCode(StrEnum):
    PII_DETECTED = "pii_detected"
    OPERATIONAL_TASK = "operational_task"
    LOW_COMPLEXITY = "low_complexity"
    TOKEN_WITHIN_LOCAL_LIMIT = "token_within_local_limit"
    HIGH_COMPLEXITY = "high_complexity"
    HIGH_TOKEN_COUNT = "high_token_count"
    LONG_CONTEXT = "long_context"
    POLICY_OVERRIDE = "policy_override"
    DEFAULT_LOCAL = "default_local"


class DetectedSignal(BaseModel):
    signal_type: str
    detail: str
    weight: float = 0.0


class RoutingDecision(BaseModel):
    target_tier: RoutingTier
    reason_code: ReasonCode
    model_id: str
    detected_signals: list[DetectedSignal] = Field(default_factory=list)
    estimated_input_tokens: int = 0
    estimated_output_tokens: int = 256
    complexity_score: float = 0.0
    estimated_cost_local_usd: float = 0.0
    estimated_cost_cloud_usd: float = 0.0
    estimated_savings_usd: float = 0.0
    explanation: str = ""


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant", "tool"]
    content: str | list[dict[str, Any]] | None = None
    name: str | None = None


class ChatCompletionRequest(BaseModel):
    model: str | None = None
    messages: list[ChatMessage]
    temperature: float | None = None
    max_tokens: int | None = None
    stream: bool = False
    response_format: dict[str, Any] | None = None


class UsageInfo(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class ChatCompletionChoice(BaseModel):
    index: int = 0
    message: ChatMessage
    finish_reason: Literal["stop", "length"] = "stop"


class ChatCompletionResponse(BaseModel):
    id: str
    object: Literal["chat.completion"] = "chat.completion"
    created: int
    model: str
    choices: list[ChatCompletionChoice]
    usage: UsageInfo


class ModelCard(BaseModel):
    id: str
    object: Literal["model"] = "model"
    created: int = 0
    owned_by: str = "local-slm-router"


class ModelsListResponse(BaseModel):
    object: Literal["list"] = "list"
    data: list[ModelCard]