"""Heuristic complexity scoring for routing."""

from __future__ import annotations

from local_slm_router.config import RoutingPolicy
from local_slm_router.models import DetectedSignal


def score_complexity(
    text: str,
    policy: RoutingPolicy,
    input_tokens: int,
) -> tuple[float, list[DetectedSignal]]:
    signals: list[DetectedSignal] = []
    lower = text.lower()
    weights = policy.get("routing", "complexity", "weights", default={}) or {}
    score = 0.0

    op_keywords = policy.get("routing", "operational_task_keywords", default=[]) or []
    op_hits = [k for k in op_keywords if k.lower() in lower]
    if op_hits:
        signals.append(
            DetectedSignal(
                signal_type="task",
                detail=f"operational:{op_hits[0]}",
                weight=-15,
            )
        )
        score -= 15

    reasoning = policy.get("routing", "reasoning_keywords", default=[]) or []
    r_hits = [k for k in reasoning if k.lower() in lower]
    if r_hits:
        w = float(weights.get("reasoning_keywords", 25))
        signals.append(
            DetectedSignal(signal_type="complexity", detail=f"reasoning:{r_hits[0]}", weight=w)
        )
        score += w

    arch = policy.get("routing", "code_architecture_keywords", default=[]) or []
    a_hits = [k for k in arch if k.lower() in lower]
    if a_hits:
        w = float(weights.get("code_architecture_keywords", 30))
        signals.append(
            DetectedSignal(
                signal_type="complexity", detail=f"code_architecture:{a_hits[0]}", weight=w
            )
        )
        score += w

    markers = policy.get("routing", "multi_step_markers", default=[]) or []
    m_count = sum(1 for m in markers if m.lower() in lower)
    if m_count >= 2:
        w = float(weights.get("multi_step_markers", 20))
        signals.append(
            DetectedSignal(
                signal_type="complexity",
                detail=f"multi_step_markers:{m_count}",
                weight=w,
            )
        )
        score += w

    escalate_tokens = int(
        policy.get("routing", "token_thresholds", "cloud_escalate_tokens", default=8192)
    )
    local_max = int(policy.get("routing", "token_thresholds", "local_max_tokens", default=4096))

    if input_tokens >= escalate_tokens:
        w = float(weights.get("long_context_bonus", 15))
        signals.append(
            DetectedSignal(
                signal_type="tokens",
                detail=f"input_tokens>={escalate_tokens}",
                weight=w + 20,
            )
        )
        score += w + 20
    elif input_tokens > local_max:
        w = float(weights.get("long_context_bonus", 15)) * 0.5
        signals.append(
            DetectedSignal(
                signal_type="tokens",
                detail=f"input_tokens>{local_max}",
                weight=w,
            )
        )
        score += w

    # Code blocks heuristic
    if "```" in text and len(text) > 800:
        signals.append(
            DetectedSignal(signal_type="complexity", detail="large_code_block", weight=10)
        )
        score += 10

    score = max(0.0, min(100.0, score))
    return score, signals