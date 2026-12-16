"""Deterministic routing classifier with explainable decisions."""

from __future__ import annotations

from local_slm_router.complexity import score_complexity
from local_slm_router.config import RoutingPolicy
from local_slm_router.models import (
    ChatMessage,
    ReasonCode,
    RoutingDecision,
    RoutingTier,
)
from local_slm_router.pii import detect_pii
from local_slm_router.tokens import estimate_tokens, flatten_messages


class RoutingClassifier:
    def __init__(self, policy: RoutingPolicy | None = None) -> None:
        self.policy = policy or RoutingPolicy.load()

    def classify(
        self,
        messages: list[ChatMessage],
        max_output_tokens: int = 256,
    ) -> RoutingDecision:
        text = flatten_messages(messages)
        input_tokens = estimate_tokens(text)
        pii_enabled = self.policy.get("pii", "patterns_enabled", default={}) or {}
        force_local_pii = bool(self.policy.get("pii", "force_local", default=True))
        pii_result = detect_pii(text, enabled=pii_enabled if pii_enabled else None)

        complexity, cx_signals = score_complexity(text, self.policy, input_tokens)
        signals = list(pii_result.signals) + cx_signals

        local_model = str(
            self.policy.get("models", "local", "default", default="qwen2.5:7b")
        )
        cloud_model = str(
            self.policy.get("models", "cloud", "default", default="gpt-4o-mini")
        )

        escalate_score = float(
            self.policy.get("routing", "complexity", "escalate_score", default=65)
        )
        escalate_tokens = int(
            self.policy.get("routing", "token_thresholds", "cloud_escalate_tokens", default=8192)
        )

        cost = self.policy.get("cost_per_million_tokens_usd", default={}) or {}
        local_rates = cost.get("local", {}) or {}
        cloud_rates = cost.get("cloud", {}) or {}
        out_tok = max_output_tokens

        def cost_usd(rates: dict, inp: int, out: int) -> float:
            return (inp * float(rates.get("input", 0)) + out * float(rates.get("output", 0))) / 1e6

        cost_local = cost_usd(local_rates, input_tokens, out_tok)
        cost_cloud = cost_usd(cloud_rates, input_tokens, out_tok)
        savings = max(0.0, cost_cloud - cost_local)

        if force_local_pii and pii_result.has_pii:
            return RoutingDecision(
                target_tier=RoutingTier.LOCAL,
                reason_code=ReasonCode.PII_DETECTED,
                model_id=local_model,
                detected_signals=signals,
                estimated_input_tokens=input_tokens,
                estimated_output_tokens=out_tok,
                complexity_score=complexity,
                estimated_cost_local_usd=cost_local,
                estimated_cost_cloud_usd=cost_cloud,
                estimated_savings_usd=savings,
                explanation="Sensitive data detected; policy forces local inference.",
            )

        lower = text.lower()
        op_keywords = self.policy.get("routing", "operational_task_keywords", default=[]) or []
        is_operational = (
            any(k.lower() in lower for k in op_keywords) and complexity < escalate_score
        )

        if input_tokens >= escalate_tokens:
            return RoutingDecision(
                target_tier=RoutingTier.CLOUD,
                reason_code=ReasonCode.HIGH_TOKEN_COUNT,
                model_id=cloud_model,
                detected_signals=signals,
                estimated_input_tokens=input_tokens,
                estimated_output_tokens=out_tok,
                complexity_score=complexity,
                estimated_cost_local_usd=cost_local,
                estimated_cost_cloud_usd=cost_cloud,
                estimated_savings_usd=0.0,
                explanation=(
                    f"Input tokens ({input_tokens}) exceed cloud escalation "
                    f"threshold ({escalate_tokens})."
                ),
            )

        if complexity >= escalate_score:
            return RoutingDecision(
                target_tier=RoutingTier.CLOUD,
                reason_code=ReasonCode.HIGH_COMPLEXITY,
                model_id=cloud_model,
                detected_signals=signals,
                estimated_input_tokens=input_tokens,
                estimated_output_tokens=out_tok,
                complexity_score=complexity,
                estimated_cost_local_usd=cost_local,
                estimated_cost_cloud_usd=cost_cloud,
                estimated_savings_usd=0.0,
                explanation=f"Complexity score {complexity:.1f} >= threshold {escalate_score}.",
            )

        if is_operational:
            return RoutingDecision(
                target_tier=RoutingTier.LOCAL,
                reason_code=ReasonCode.OPERATIONAL_TASK,
                model_id=local_model,
                detected_signals=signals,
                estimated_input_tokens=input_tokens,
                estimated_output_tokens=out_tok,
                complexity_score=complexity,
                estimated_cost_local_usd=cost_local,
                estimated_cost_cloud_usd=cost_cloud,
                estimated_savings_usd=savings,
                explanation=(
                    "Operational task pattern with acceptable complexity; routed to local SLM."
                ),
            )

        if complexity < escalate_score * 0.6 and input_tokens < escalate_tokens:
            return RoutingDecision(
                target_tier=RoutingTier.LOCAL,
                reason_code=ReasonCode.LOW_COMPLEXITY,
                model_id=local_model,
                detected_signals=signals,
                estimated_input_tokens=input_tokens,
                estimated_output_tokens=out_tok,
                complexity_score=complexity,
                estimated_cost_local_usd=cost_local,
                estimated_cost_cloud_usd=cost_cloud,
                estimated_savings_usd=savings,
                explanation="Low complexity and within token limits; routed to local SLM.",
            )

        return RoutingDecision(
            target_tier=RoutingTier.LOCAL,
            reason_code=ReasonCode.DEFAULT_LOCAL,
            model_id=local_model,
            detected_signals=signals,
            estimated_input_tokens=input_tokens,
            estimated_output_tokens=out_tok,
            complexity_score=complexity,
            estimated_cost_local_usd=cost_local,
            estimated_cost_cloud_usd=cost_cloud,
            estimated_savings_usd=savings,
            explanation="Default policy prefers local unless complexity or tokens escalate.",
        )