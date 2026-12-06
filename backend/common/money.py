"""Money helpers. Money is always Decimal, never float.

Prices are stored ex GST. GST is worked out here and nowhere else.
"""

from decimal import ROUND_HALF_UP, Decimal

GST_RATE = Decimal("0.10")
CENT = Decimal("0.01")


def to_money(value: Decimal | int | str) -> Decimal:
    """Round to cents the way people expect: 0.005 goes up to 0.01.

    Floats are refused because they can't hold amounts like 0.1 exactly.
    """
    if isinstance(value, float):
        raise TypeError("Use Decimal or str for money, not float.")
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def gst_amount(amount_ex_gst: Decimal, gst_applicable: bool = True) -> Decimal:
    """GST on one line. GST-free items (much basic food) return 0.00."""
    if not gst_applicable:
        return to_money(0)
    return to_money(to_money(amount_ex_gst) * GST_RATE)


def add_gst(amount_ex_gst: Decimal, gst_applicable: bool = True) -> Decimal:
    """Line total including GST."""
    return to_money(amount_ex_gst) + gst_amount(amount_ex_gst, gst_applicable)
