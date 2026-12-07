from django.urls import path

from . import views

urlpatterns = [
    path("", views.page_list_view, name="pages"),
    path("order", views.page_order_view, name="page-order"),
    path("public/<slug:slug>", views.public_page_view, name="public-page"),
    path("<int:pk>", views.page_detail_view, name="page"),
    path("<int:pk>/images", views.page_image_view, name="page-images"),
]
