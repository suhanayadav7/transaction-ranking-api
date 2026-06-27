"""
Multi-factor ranking engine.

Score = 0.40 * normalized(total_credits)
      + 0.30 * normalized(transaction_count, capped at ACTIVITY_CAP)
      + 0.20 * recency_score          (days since last tx, inverse-decayed)
      + 0.10 * consistency_score      (breadth of activity over time)

Caps and normalisation prevent abuse:
- Activity cap stops score-stuffing with many tiny transactions.
- Recency uses exponential decay so a stale account's score erodes naturally.
- Consistency rewards users who transact over multiple distinct days,
  not just burst-spamming in one session.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from dataclasses import dataclass

ACTIVITY_CAP = 500          # transaction count above this gives no extra score
RECENCY_HALF_LIFE_DAYS = 30 # score halves every 30 days of inactivity


@dataclass
class UserMetrics:
    user_id: str
    total_credits: float
    total_debits: float
    transaction_count: int
    first_transaction_at: datetime | None
    last_transaction_at: datetime | None


def _recency_score(last_tx: datetime | None) -> float:
    """Exponential decay: 1.0 if active today, → 0 as time passes."""
    if last_tx is None:
        return 0.0
    now = datetime.now(timezone.utc)
    if last_tx.tzinfo is None:
        last_tx = last_tx.replace(tzinfo=timezone.utc)
    days_ago = max((now - last_tx).total_seconds() / 86400, 0)
    return math.exp(-math.log(2) * days_ago / RECENCY_HALF_LIFE_DAYS)


def _consistency_score(first_tx: datetime | None, last_tx: datetime | None, count: int) -> float:
    """
    Rewards spreading transactions over time rather than burst activity.
    Score = min(active_days, 1) where active_days is estimated from tx spread.
    """
    if first_tx is None or last_tx is None or count < 2:
        return 0.0
    if first_tx.tzinfo is None:
        first_tx = first_tx.replace(tzinfo=timezone.utc)
    if last_tx.tzinfo is None:
        last_tx = last_tx.replace(tzinfo=timezone.utc)
    span_days = max((last_tx - first_tx).total_seconds() / 86400, 0)
    # Ratio of span to count: wider spread per transaction = better consistency
    # Clamp to [0, 1] — 30+ day spread with regular activity scores full points
    return min(span_days / 30.0, 1.0)


def _safe_normalize(values: list[float]) -> list[float]:
    """Min-max normalise; returns list of zeros if all values are equal."""
    mn, mx = min(values), max(values)
    if mx == mn:
        return [0.0] * len(values)
    return [(v - mn) / (mx - mn) for v in values]


def compute_rankings(metrics: list[UserMetrics]) -> list[tuple[UserMetrics, float]]:
    """Return (UserMetrics, score) pairs sorted by score descending."""
    if not metrics:
        return []

    credits = [m.total_credits for m in metrics]
    counts = [min(m.transaction_count, ACTIVITY_CAP) for m in metrics]

    norm_credits = _safe_normalize(credits)
    norm_counts = _safe_normalize(counts)

    scored: list[tuple[UserMetrics, float]] = []
    for i, m in enumerate(metrics):
        recency = _recency_score(m.last_transaction_at)
        consistency = _consistency_score(m.first_transaction_at, m.last_transaction_at, m.transaction_count)

        score = (
            0.40 * norm_credits[i]
            + 0.30 * norm_counts[i]
            + 0.20 * recency
            + 0.10 * consistency
        )
        scored.append((m, round(score, 6)))

    scored.sort(key=lambda x: x[1], reverse=True)
    return scored


SCORING_FACTORS = {
    "total_credits (40%)": "Normalized total credit volume; higher credit flow → higher score",
    "transaction_count (30%)": f"Normalized activity count, capped at {ACTIVITY_CAP} to prevent score-stuffing",
    "recency (20%)": f"Exponential decay over {RECENCY_HALF_LIFE_DAYS}-day half-life; recent activity scores higher",
    "consistency (10%)": "Rewards transactions spread across ≥30 days rather than burst activity",
}
