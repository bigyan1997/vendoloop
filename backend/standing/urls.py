from django.urls import path

from . import views

ADMIN = "admin/customers/<int:customer_id>"

urlpatterns = [
    # Customers: their own regular orders.
    path("", views.my_standing_orders_view, name="my-standing"),
    path("<int:pk>", views.my_standing_order_view, name="my-standing-one"),
    path("<int:pk>/pause", views.my_standing_action_view, {"action": "pause"}),
    path("<int:pk>/resume", views.my_standing_action_view, {"action": "resume"}),
    path("orders/<int:number>/skip", views.skip_my_order_view, name="my-standing-skip"),
    # The wholesaler's team: any customer's.
    path(ADMIN, views.admin_standing_orders_view, name="admin-standing"),
    path(f"{ADMIN}/<int:pk>", views.admin_standing_order_view, name="admin-standing-one"),
    path(f"{ADMIN}/<int:pk>/pause", views.admin_standing_action_view, {"action": "pause"}),
    path(f"{ADMIN}/<int:pk>/resume", views.admin_standing_action_view, {"action": "resume"}),
    path("admin/orders/<int:number>/skip", views.admin_skip_order_view, name="admin-standing-skip"),
]
