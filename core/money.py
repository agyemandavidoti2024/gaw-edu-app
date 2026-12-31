"""Decimal money helpers.

Database aggregates (especially ``Sum`` on SQLite) can return ``float``
values such as ``6700.790000000001`` for Decimal columns.  All money
arithmetic and display must go through these helpers so amounts are
always exact to the pesewa (2 decimal places).
"""
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


def money(value):
    """Return ``value`` as a Decimal quantized to 2 decimal places."""
    if value is None:
        return ZERO
    try:
        amount = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError):
        return ZERO
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def format_money(value, thousands=True):
    """Format money for display: ``6,700.79`` (or ``6700.79`` for CSV)."""
    amount = money(value)
    return f"{amount:,.2f}" if thousands else f"{amount:.2f}"
