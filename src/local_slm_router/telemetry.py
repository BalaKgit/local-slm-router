"""In-memory telemetry aggregation for dashboard and /api/telemetry."""

from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass, field

from local_slm_router.models import RoutingDecision, RoutingTier


@dataclass
class RequestRecord:
    timestamp: float
    target: RoutingTier
    reason_code: str
    model_id: str
    latency_ms: float
    prompt_tokens: int
    completion_tokens: int
    savings_usd: float
    prompt_preview: str = ""


@dataclass
class TelemetryStore:
    max_recent: int = 200
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _recent: deque[RequestRecord] = field(default_factory=lambda: deque(maxlen=200))
    local_count: int = 0
    cloud_count: int = 0
    cumulative_savings_usd: float = 0.0
    local_latencies: list[float] = field(default_factory=list)
    cloud_latencies: list[float] = field(default_factory=list)

    def record(
        self,
        decision: RoutingDecision,
        latency_ms: float,
        prompt_tokens: int,
        completion_tokens: int,
        prompt_preview: str = "",
    ) -> None:
        if decision.target_tier == RoutingTier.LOCAL:
            savings = decision.estimated_savings_usd
        else:
            savings = 0.0
        rec = RequestRecord(
            timestamp=time.time(),
            target=decision.target_tier,
            reason_code=decision.reason_code.value,
            model_id=decision.model_id,
            latency_ms=latency_ms,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            savings_usd=savings,
            prompt_preview=prompt_preview[:120],
        )
        with self._lock:
            self._recent.appendleft(rec)
            if decision.target_tier == RoutingTier.LOCAL:
                self.local_count += 1
                self.local_latencies.append(latency_ms)
                self.cumulative_savings_usd += savings
            else:
                self.cloud_count += 1
                self.cloud_latencies.append(latency_ms)
            if len(self.local_latencies) > 1000:
                self.local_latencies = self.local_latencies[-500:]
            if len(self.cloud_latencies) > 1000:
                self.cloud_latencies = self.cloud_latencies[-500:]

    @staticmethod
    def _percentile(values: list[float], p: float) -> float:
        if not values:
            return 0.0
        s = sorted(values)
        idx = int(round((p / 100) * (len(s) - 1)))
        return s[idx]

    def snapshot(self) -> dict:
        with self._lock:
            total = self.local_count + self.cloud_count
            local_pct = (self.local_count / total * 100) if total else 0.0
            cloud_pct = (self.cloud_count / total * 100) if total else 0.0
            recent = [
                {
                    "timestamp": r.timestamp,
                    "target": r.target.value,
                    "reason_code": r.reason_code,
                    "model_id": r.model_id,
                    "latency_ms": round(r.latency_ms, 2),
                    "prompt_tokens": r.prompt_tokens,
                    "completion_tokens": r.completion_tokens,
                    "savings_usd": round(r.savings_usd, 6),
                    "prompt_preview": r.prompt_preview,
                }
                for r in list(self._recent)[:50]
            ]
            return {
                "total_requests": total,
                "local_count": self.local_count,
                "cloud_count": self.cloud_count,
                "local_percent": round(local_pct, 2),
                "cloud_percent": round(cloud_pct, 2),
                "cumulative_savings_usd": round(self.cumulative_savings_usd, 4),
                "latency_ms": {
                    "local": {
                        "p50": round(self._percentile(self.local_latencies, 50), 2),
                        "p95": round(self._percentile(self.local_latencies, 95), 2),
                    },
                    "cloud": {
                        "p50": round(self._percentile(self.cloud_latencies, 50), 2),
                        "p95": round(self._percentile(self.cloud_latencies, 95), 2),
                    },
                },
                "recent_decisions": recent,
            }


# Module-level singleton for the running server
telemetry = TelemetryStore()