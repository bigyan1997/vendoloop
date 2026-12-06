from decimal import Decimal

import pytest

from common.money import add_gst, gst_amount, to_money


def test_to_money_rounds_half_up_to_cents():
    assert to_money("1.005") == Decimal("1.01")
    assert to_money("1.004") == Decimal("1.00")
    assert to_money(3) == Decimal("3.00")


def test_to_money_refuses_floats():
    with pytest.raises(TypeError):
        to_money(0.1)


def test_add_gst_adds_ten_percent():
    assert add_gst(Decimal("10.00")) == Decimal("11.00")
    assert gst_amount(Decimal("10.00")) == Decimal("1.00")


def test_gst_free_items_have_no_gst():
    assert gst_amount(Decimal("10.00"), gst_applicable=False) == Decimal("0.00")
    assert add_gst(Decimal("10.00"), gst_applicable=False) == Decimal("10.00")


def test_gst_is_rounded_per_line():
    # 10% of 0.05 is 0.005, which rounds up to 0.01.
    assert gst_amount(Decimal("0.05")) == Decimal("0.01")
    assert add_gst(Decimal("0.05")) == Decimal("0.06")
