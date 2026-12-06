import pytest

from common.errors import FeatureNotAvailable, PlanLimitReached
from tenants.entitlements import has_feature, require_feature, require_within_limit, within_limit
from tenants.tests.factories import PlanFactory, TenantFactory


@pytest.fixture
def tenant(db):
    plan = PlanFactory(
        limits={"customers": 30, "products": None},
        features={"xero": True, "custom_domain": False},
    )
    return TenantFactory(plan=plan)


def test_features_must_be_switched_on_explicitly(tenant):
    assert has_feature(tenant, "xero") is True
    assert has_feature(tenant, "custom_domain") is False
    assert has_feature(tenant, "not_in_plan") is False


def test_limit_allows_up_to_and_including_the_limit(tenant):
    assert within_limit(tenant, "customers", 30) is True
    assert within_limit(tenant, "customers", 31) is False


def test_null_limit_means_unlimited(tenant):
    assert within_limit(tenant, "products", 1_000_000) is True


def test_unknown_limit_key_is_an_error_not_unlimited(tenant):
    with pytest.raises(KeyError):
        within_limit(tenant, "custmers", 1)


def test_require_helpers_raise_upgrade_errors(tenant):
    with pytest.raises(PlanLimitReached):
        require_within_limit(tenant, "customers", 31)
    with pytest.raises(FeatureNotAvailable):
        require_feature(tenant, "custom_domain")
    require_feature(tenant, "xero")  # no error


@pytest.mark.django_db
def test_growth_plan_exists_after_migrations():
    from tenants.models import Plan

    growth = Plan.objects.get(code="growth")
    assert growth.limits["customers"] == 150
    assert growth.features["standing_orders"] is True
