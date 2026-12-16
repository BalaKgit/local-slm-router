"""Telemetry aggregation tests."""

from local_slm_router.models import ReasonCode, RoutingDecision, RoutingTier
from local_slm_router.telemetry import TelemetryStore


def _decision(tier: RoutingTier, savings: float = 0.01) -> RoutingDecision:
    return RoutingDecision(
        target_tier=tier,
        reason_code=ReasonCode.LOW_COMPLEXITY,
        model_id="qwen2.5:7b" if tier == RoutingTier.LOCAL else "gpt-4o-mini",
        estimated_savings_usd=savings,
    )


def test_telemetry_split_and_savings():
    store = TelemetryStore()
    store.record(_decision(RoutingTier.LOCAL, 0.02), 100, 10, 5)
    store.record(_decision(RoutingTier.LOCAL, 0.03), 110, 12, 6)
    store.record(_decision(RoutingTier.CLOUD, 0), 400, 50, 20)
    snap = store.snapshot()
    assert snap["total_requests"] == 3
    assert snap["local_count"] == 2
    assert snap["cloud_count"] == 1
    assert snap["cumulative_savings_usd"] == 0.05
    assert snap["latency_ms"]["local"]["p50"] > 0