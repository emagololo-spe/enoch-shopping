from django.urls import path
from rest_framework.routers import DefaultRouter
from .views import CategoryViewSet, ProductViewSet, ProductImageUploadView

router = DefaultRouter()
router.register("categories", CategoryViewSet, basename="categories")
router.register("products", ProductViewSet, basename="products")
urlpatterns = [
    path("products/<int:product_id>/images/upload/", ProductImageUploadView.as_view(), name="product-image-upload"),
] + router.urls
