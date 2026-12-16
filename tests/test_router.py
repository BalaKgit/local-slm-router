"""Routing classifier tests."""

from local_slm_router.models import ChatMessage, ReasonCode, RoutingTier
from local_slm_router.router import RoutingClassifier


def test_pii_forces_local(policy):
    clf = RoutingClassifier(policy)
    decision = clf.classify(
        [ChatMessage(role="user", content="Contact me at secret@example.com please")]
    )
    assert decision.target_tier == RoutingTier.LOCAL
    assert decision.reason_code == ReasonCode.PII_DETECTED


def test_api_key_forces_local(policy):
    clf = RoutingClassifier(policy)
    decision = clf.classify(
        [ChatMessage(role="user", content="Here is my key sk-abcdefghijklmnopqrstuvwxyz123456")]
    )
    assert decision.target_tier == RoutingTier.LOCAL
    assert decision.reason_code == ReasonCode.PII_DETECTED


def test_operational_summarize_local(policy):
    clf = RoutingClassifier(policy)
    decision = clf.classify(
        [ChatMessage(role="user", content="Summarize the following text in bullet points.")]
    )
    assert decision.target_tier == RoutingTier.LOCAL
    assert decision.reason_code in (
        ReasonCode.OPERATIONAL_TASK,
        ReasonCode.LOW_COMPLEXITY,
        ReasonCode.DEFAULT_LOCAL,
    )


def test_complexity_escalates_to_cloud(policy):
    clf = RoutingClassifier(policy)
    prompt = (
        "Analyze deeply using chain of thought and step by step reasoning. "
        "Design microservices architecture and distributed system design with "
        "a full migration strategy and database schema design. "
        "First, list constraints. Second, compare trade-offs. Third, derive the plan."
    )
    decision = clf.classify([ChatMessage(role="user", content=prompt)])
    assert decision.target_tier == RoutingTier.CLOUD
    assert decision.reason_code == ReasonCode.HIGH_COMPLEXITY
    assert decision.complexity_score >= 65


def test_high_token_escalates(policy):
    clf = RoutingClassifier(policy)
    long_text = "token " * 10000
    decision = clf.classify([ChatMessage(role="user", content=long_text)])
    assert decision.target_tier == RoutingTier.CLOUD
    assert decision.reason_code == ReasonCode.HIGH_TOKEN_COUNT


def test_routing_decision_has_cost_fields(policy):
    clf = RoutingClassifier(policy)
    decision = clf.classify([ChatMessage(role="user", content="Classify this label.")])
    assert decision.estimated_savings_usd >= 0
    assert decision.explanation