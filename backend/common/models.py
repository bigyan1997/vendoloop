"""TenantModel: the base for every table that belongs to one wholesaler."""

from django.db import models


class TenantQuerySet(models.QuerySet):
    def for_tenant(self, tenant):
        """Only this wholesaler's rows. Use it on every query of a tenant model."""
        if tenant is None:
            # Better to fail loudly than to quietly return every wholesaler's data.
            raise ValueError("for_tenant() needs a tenant.")
        return self.filter(tenant=tenant)


class TenantModel(models.Model):
    tenant = models.ForeignKey(
        "tenants.Tenant",
        on_delete=models.PROTECT,  # Never delete a wholesaler's data by accident.
        related_name="+",
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = TenantQuerySet.as_manager()

    class Meta:
        abstract = True
