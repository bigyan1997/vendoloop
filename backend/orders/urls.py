from django.urls import path

from . import views

urlpatterns = [
    # Customers (and staff viewing as a customer)
    path("checkout", views.checkout_view, name="order-checkout"),
    path("quote", views.quote_view, name="order-quote"),
    path("usuals", views.usuals_view, name="order-usuals"),
    path("", views.my_orders_view, name="my-orders"),
    path("<int:number>", views.my_order_view, name="my-order"),
    path("<int:number>/lines/<int:line_id>", views.my_order_line_view, name="my-order-line"),
    # Wholesaler admin
    path("admin", views.admin_orders_view, name="admin-orders"),
    path("admin/summary", views.admin_summary_view, name="admin-order-summary"),
    path("admin/<int:number>", views.admin_order_view, name="admin-order"),
    path("admin/<int:number>/lines", views.admin_add_line_view, name="admin-order-lines"),
    path("admin/<int:number>/lines/<int:line_id>", views.admin_line_view, name="admin-order-line"),
    path("admin/<int:number>/cancel", views.admin_cancel_view, name="admin-order-cancel"),
    path("admin/<int:number>/delivered", views.admin_delivered_view, name="admin-order-delivered"),
]
