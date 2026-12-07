from accounts.models import Role
from accounts.tests.factories import TEST_PASSWORD, CafeMembershipFactory, StaffMembershipFactory
from accounts.tests.helpers import bearer, host, login


class Api:
    """A signed-in caller on one wholesaler's site."""

    def __init__(self, client, tenant, access):
        self.client, self.tenant, self.headers = client, tenant, bearer(access)

    def get(self, url, **params):
        return self.client.get(url, params, HTTP_HOST=host(self.tenant), **self.headers)

    def post(self, url, data=None, **extra):
        if data is not None and "format" not in extra:
            return self.client.post(
                url,
                data,
                content_type="application/json",
                HTTP_HOST=host(self.tenant),
                **self.headers,
            )
        extra.pop("format", None)
        return self.client.post(
            url, data or {}, HTTP_HOST=host(self.tenant), **self.headers, **extra
        )

    def patch(self, url, data):
        return self.client.patch(
            url, data, content_type="application/json", HTTP_HOST=host(self.tenant), **self.headers
        )

    def put(self, url, data):
        return self.client.put(
            url, data, content_type="application/json", HTTP_HOST=host(self.tenant), **self.headers
        )

    def delete(self, url):
        return self.client.delete(url, HTTP_HOST=host(self.tenant), **self.headers)


def staff_api(client, tenant, role=Role.TENANT_STAFF) -> Api:
    staff = StaffMembershipFactory(tenant=tenant, role=role)
    response = login(client, tenant, staff.user.email, TEST_PASSWORD)
    assert response.status_code == 200, response.json()
    return Api(client, tenant, response.json()["access"])


def cafe_api(client, tenant, status="approved") -> Api:
    cafe = CafeMembershipFactory(customer__tenant=tenant, customer__status=status)
    response = login(client, tenant, cafe.user.email, TEST_PASSWORD)
    assert response.status_code == 200, response.json()
    return Api(client, tenant, response.json()["access"])
