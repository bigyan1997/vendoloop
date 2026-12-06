from rest_framework import serializers

from .models import Membership


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(max_length=256, trim_whitespace=False)


def me_data(user, membership: Membership | None) -> dict:
    customer = membership.customer if membership and membership.customer_id else None
    return {
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "email_verified": user.email_verified,
        },
        "membership": (
            {
                "role": membership.role,
                "customer": (
                    {
                        "id": customer.id,
                        "business_name": customer.business_name,
                        "status": customer.status,
                        "can_order": customer.can_order,
                    }
                    if customer
                    else None
                ),
            }
            if membership
            else None
        ),
    }
