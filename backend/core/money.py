"""Money rules, in one place. Every amount is NUMERIC(12,2) in the database and `Decimal` in code,
never float. Round exactly once, where the amount is first stored; compare stored values exactly,
with no tolerance."""

from decimal import ROUND_HALF_UP, Decimal

MONEY = Decimal("0.01")


def money(value) -> Decimal:
    """Round to whole paise, half up. Call this once, when the amount is first computed."""
    return Decimal(value).quantize(MONEY, rounding=ROUND_HALF_UP)


def split_amount(total, parts: int) -> list[Decimal]:
    """Split `total` into `parts` instalments that sum to it exactly. Every part but the last is
    the total divided by `parts`, rounded down to the paisa; the last part takes the remainder,
    so the parts always add up to the stored total."""
    if parts < 1:
        raise ValueError("parts must be at least 1")
    total = money(total)
    paise = int(total / MONEY)
    base = paise // parts
    amounts = [base] * (parts - 1) + [paise - base * (parts - 1)]
    return [Decimal(a) * MONEY for a in amounts]
