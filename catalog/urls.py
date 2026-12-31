from django.urls import path
from rest_framework.routers import DefaultRouter
from .views import CategoryViewSet, ProductViewSet, ProductImageUploadView, ProductImageAttachView, ProductImagePublicView
from .inventory import InventoryAdjustmentReviewView, InventoryCountReviewView, SellerInventoryCountView, SellerInventoryView

router = DefaultRouter()
router.register("categories", CategoryViewSet, basename="categories")
router.register("products", ProductViewSet, basename="products")
urlpatterns = [
    path("inventory/count-submissions/", InventoryCountReviewView.as_view(), name="inventory-count-review-queue"),
    path("inventory/count-submissions/<int:count_id>/review/", InventoryCountReviewView.as_view(), name="inventory-count-review"),
    path("inventory/adjustment-requests/", InventoryAdjustmentReviewView.as_view(), name="inventory-adjustment-review-queue"),
    path("inventory/adjustment-requests/<int:request_id>/review/", InventoryAdjustmentReviewView.as_view(), name="inventory-adjustment-review"),
    path("products/<int:product_id>/inventory/count/", SellerInventoryCountView.as_view(), name="seller-product-inventory-count"),
    path("products/<int:product_id>/inventory/", SellerInventoryView.as_view(), name="seller-product-inventory"),
    path("products/<int:product_id>/images/<int:image_id>/", ProductImagePublicView.as_view(), name="product-image-public"),
    path("products/<int:product_id>/images/upload/", ProductImageUploadView.as_view(), name="product-image-upload"),
    path("products/<int:product_id>/images/attach/", ProductImageAttachView.as_view(), name="product-image-attach"),
] + router.urls
