"""PII and secret pattern detection."""

from __future__ import annotations

import re
from dataclasses import dataclass

from local_slm_router.models import DetectedSignal

EMAIL_RE = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b",
    re.IGNORECASE,
)
SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
SSN_PLAIN_RE = re.compile(r"\b\d{9}\b")
API_KEY_PATTERNS = [
    (re.compile(r"\bsk-[A-Za-z0-9]{20,}\b"), "openai_sk"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "aws_access_key"),
    (re.compile(r"\bghp_[A-Za-z0-9]{36,}\b"), "github_pat"),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"), "slack_token"),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"), "google_api_key"),
]
CREDIT_CARD_RE = re.compile(r"\b(?:\d[ -]*?){13,19}\b")
PHONE_US_RE = re.compile(r"\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b")


@dataclass
class PIIDetectionResult:
    has_pii: bool
    signals: list[DetectedSignal]


def _luhn_ok(digits: str) -> bool:
    if len(digits) < 13:
        return False
    total = 0
    reverse = digits[::-1]
    for i, ch in enumerate(reverse):
        n = int(ch)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def detect_pii(text: str, enabled: dict[str, bool] | None = None) -> PIIDetectionResult:
    enabled = enabled or {}
    signals: list[DetectedSignal] = []
    lower = text.lower()

    def on(flag: str, default: bool = True) -> bool:
        return enabled.get(flag, default)

    if on("email") and EMAIL_RE.search(text):
        signals.append(DetectedSignal(signal_type="pii", detail="email_address", weight=100))

    if on("ssn") and (
        SSN_RE.search(text)
        or (len(text) < 5000 and SSN_PLAIN_RE.search(text) and "ssn" in lower)
    ):
        signals.append(DetectedSignal(signal_type="pii", detail="ssn_pattern", weight=100))

    if on("api_key"):
        for pattern, name in API_KEY_PATTERNS:
            if pattern.search(text):
                signals.append(
                    DetectedSignal(signal_type="secret", detail=name, weight=100)
                )
                break

    if on("credit_card"):
        for m in CREDIT_CARD_RE.finditer(text):
            digits = re.sub(r"\D", "", m.group())
            if 13 <= len(digits) <= 19 and _luhn_ok(digits):
                signals.append(
                    DetectedSignal(signal_type="pii", detail="credit_card", weight=100)
                )
                break

    if on("phone_us") and PHONE_US_RE.search(text):
        signals.append(DetectedSignal(signal_type="pii", detail="us_phone", weight=80))

    return PIIDetectionResult(has_pii=len(signals) > 0, signals=signals)