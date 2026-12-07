from django.urls import path

from . import views

urlpatterns = [
    path("price-lists", views.price_list_list_view, name="price-list-list"),
    path("price-lists/<int:pk>", views.price_list_detail_view, name="price-list-detail"),
    path("price-lists/<int:pk>/archive", views.price_list_archive_view, name="price-list-archive"),
    path("price-lists/<int:pk>/restore", views.price_list_restore_view, name="price-list-restore"),
    path("price-lists/<int:pk>/items", views.price_list_items_view, name="price-list-items"),
    path(
        "price-lists/<int:pk>/import/preview",
        views.import_preview_view,
        name="price-list-import-preview",
    ),
    path(
        "price-lists/<int:pk>/import/commit",
        views.import_commit_view,
        name="price-list-import-commit",
    ),
    path("import/template", views.import_template_view, name="price-list-import-template"),
    path("groups", views.group_list_view, name="group-list"),
    path("groups/<int:pk>", views.group_detail_view, name="group-detail"),
    path("customers", views.customer_list_view, name="customer-list"),
    path("customers/<int:pk>", views.customer_detail_view, name="customer-detail"),
    path("customers/<int:pk>/overrides", views.override_list_view, name="override-list"),
    path("customers/<int:pk>/quote", views.quote_view, name="quote"),
    path("overrides/<int:pk>", views.override_detail_view, name="override-detail"),
]
