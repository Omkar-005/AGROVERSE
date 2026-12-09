"""Scoring helpers shared by matching in every module.

Scores are dimensionless 0..100 and may be floats. Money and quantities are never floats:
convert at the edge, only for ranking.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Component:
    name: str
    score: float  # 0..100
    weight: float
    explanation: str


def clamp(value: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, value))


def linear_falloff(value: float, ideal: float, limit: float) -> float:
    """100 at or inside `ideal`, 0 at or beyond `limit`, linear between. Needs ideal < limit."""
    if limit <= ideal:
        raise ValueError("limit must exceed ideal")
    if value <= ideal:
        return 100.0
    if value >= limit:
        return 0.0
    return clamp(100.0 * (limit - value) / (limit - ideal))


def weighted_score(components: list[Component]) -> dict:
    total_w = sum(c.weight for c in components)
    if total_w <= 0:
        raise ValueError("weights must sum to a positive number")
    score = sum(c.score * c.weight for c in components) / total_w
    return {
        "score": round(score, 1),
        "components": [
            {"name": c.name, "score": round(c.score, 1), "weight": c.weight} for c in components
        ],
        "explanations": [c.explanation for c in components],
    }
