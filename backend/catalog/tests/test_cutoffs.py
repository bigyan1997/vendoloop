"""Cutoff fallback (variant -> category -> wholesaler) and lock time, in Sydney time."""

from datetime import UTC, date, datetime, time

import pytest

from catalog.selectors import cutoff_rule, lock_at
from catalog.tests.factories import VariantFactory

pytestmark = pytest.mark.django_db


def test_falls_back_to_the_wholesaler_default():
    rule = cutoff_rule(VariantFactory())
    assert (rule.days_before, rule.at, rule.source) == (1, time(14, 0), "tenant")


def test_category_cutoff_beats_the_default():
    variant = VariantFactory(
        product__category__cutoff_days_before=2, product__category__cutoff_time=time(10, 0)
    )
    assert cutoff_rule(variant).source == "category"
    assert cutoff_rule(variant).days_before == 2


def test_variant_cutoff_beats_the_category():
    variant = VariantFactory(
        cutoff_days_before=0,
        cutoff_time=time(6, 30),
        product__category__cutoff_days_before=2,
        product__category__cutoff_time=time(10, 0),
    )
    rule = cutoff_rule(variant)
    assert (rule.days_before, rule.at, rule.source) == (0, time(6, 30), "variant")


def test_lock_time_is_sydney_wall_clock():
    variant = VariantFactory()  # 1 day before at 2 pm
    # Delivery Wednesday 10/06/2026 (winter, AEST = UTC+10) -> locks Tue 9/6 at 2 pm Sydney.
    locked = lock_at(variant, date(2026, 6, 10))
    assert locked.astimezone(UTC) == datetime(2026, 6, 9, 4, 0, tzinfo=UTC)


def test_lock_time_follows_daylight_saving():
    variant = VariantFactory()
    # Summer (AEDT = UTC+11): 2 pm Sydney is 3 am UTC.
    locked = lock_at(variant, date(2026, 12, 10))
    assert locked.astimezone(UTC) == datetime(2026, 12, 9, 3, 0, tzinfo=UTC)
