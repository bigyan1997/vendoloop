from django.urls import path

from . import views

urlpatterns = [
    path("suppliers", views.supplier_list_view, name="supplier-list"),
    path("suppliers/<int:pk>", views.supplier_detail_view, name="supplier-detail"),
    path("categories", views.category_list_view, name="category-list"),
    path("categories/<int:pk>", views.category_detail_view, name="category-detail"),
    path("categories/delete-empty", views.category_delete_empty_view, name="category-delete-empty"),
    path("products", views.product_list_view, name="product-list"),
    path("products/<int:pk>", views.product_detail_view, name="product-detail"),
    path("products/<int:pk>/image", views.product_image_view, name="product-image"),
    path("products/<int:pk>/archive", views.product_archive_view, name="product-archive"),
    path("products/<int:pk>/restore", views.product_restore_view, name="product-restore"),
    path("products/<int:pk>/variants", views.product_add_variant_view, name="product-add-variant"),
    path("variants/<int:pk>", views.variant_detail_view, name="variant-detail"),
    path("variants/<int:pk>/archive", views.variant_archive_view, name="variant-archive"),
    path("variants/<int:pk>/restore", views.variant_restore_view, name="variant-restore"),
    path("privacy-groups", views.privacy_group_list_view, name="privacy-group-list"),
    path("privacy-groups/<int:pk>", views.privacy_group_detail_view, name="privacy-group-detail"),
    path("customers/<int:pk>/privacy-groups", views.customer_privacy_view, name="customer-privacy"),
    path("import/template", views.import_template_view, name="import-template"),
    path("import/preview", views.import_preview_view, name="import-preview"),
    path("import/commit", views.import_commit_view, name="import-commit"),
    path("browse", views.browse_view, name="browse"),
    path("browse/preview", views.browse_preview_view, name="browse-preview"),
]
