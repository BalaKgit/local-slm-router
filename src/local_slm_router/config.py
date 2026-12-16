"""Load routing policy from YAML and environment."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings


def _default_policy_path() -> Path:
    env = os.environ.get("ROUTER_POLICY_PATH")
    if env:
        return Path(env)
    # Installed package: policies next to pyproject; dev: repo root
    here = Path(__file__).resolve().parent
    candidates = [
        here.parent.parent.parent / "policies" / "default_routing.yaml",
        here.parent.parent / "policies" / "default_routing.yaml",
        Path.cwd() / "policies" / "default_routing.yaml",
    ]
    for p in candidates:
        if p.is_file():
            return p
    return candidates[0]


class AppSettings(BaseSettings):
    host: str = Field(default="0.0.0.0", validation_alias="ROUTER_HOST")
    port: int = Field(default=8080, validation_alias="ROUTER_PORT")
    policy_path: str = Field(default="", validation_alias="ROUTER_POLICY_PATH")
    mode: str = Field(default="", validation_alias="ROUTER_MODE")
    ollama_base_url: str = Field(
        default="http://127.0.0.1:11434", validation_alias="OLLAMA_BASE_URL"
    )
    openai_api_key: str = Field(default="", validation_alias="OPENAI_API_KEY")
    openai_base_url: str = Field(
        default="https://api.openai.com/v1", validation_alias="OPENAI_BASE_URL"
    )
    anthropic_api_key: str = Field(default="", validation_alias="ANTHROPIC_API_KEY")

    model_config = {"extra": "ignore"}

    def resolved_mode(self) -> str:
        if self.mode:
            return self.mode.lower()
        if os.environ.get("ROUTER_FORCE_MOCK") == "1":
            return "mock"
        has_cloud = bool(self.openai_api_key or self.anthropic_api_key)
        # In tests/dev without keys, default mock
        if not has_cloud:
            return "mock"
        return "live"


class RoutingPolicy(BaseModel):
    raw: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def load(cls, path: Path | None = None) -> RoutingPolicy:
        p = path or _default_policy_path()
        if not p.is_file():
            return cls(raw=_builtin_defaults())
        with p.open(encoding="utf-8") as f:
            raw = yaml.safe_load(f) or {}
        return cls(raw=raw)

    def get(self, *keys: str, default: Any = None) -> Any:
        node: Any = self.raw
        for k in keys:
            if not isinstance(node, dict):
                return default
            node = node.get(k, default)
        return node


def _builtin_defaults() -> dict[str, Any]:
    return {
        "routing": {
            "token_thresholds": {"local_max_tokens": 4096, "cloud_escalate_tokens": 8192},
            "complexity": {"escalate_score": 65, "weights": {}},
            "operational_task_keywords": ["summarize", "classify"],
            "reasoning_keywords": ["step by step"],
            "code_architecture_keywords": ["architecture"],
            "multi_step_markers": ["1.", "2."],
        },
        "models": {
            "local": {"default": "qwen2.5:7b", "aliases": {}},
            "cloud": {"default": "gpt-4o-mini"},
        },
        "cost_per_million_tokens_usd": {
            "local": {"input": 0.0, "output": 0.0},
            "cloud": {"input": 0.15, "output": 0.60},
        },
        "pii": {"force_local": True, "patterns_enabled": {}},
        "latency_simulation_ms": {"mock": {"local_p50": 120, "cloud_p50": 450}},
    }