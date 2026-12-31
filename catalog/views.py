
from django.conf import settings
from django.db import transaction
from django.db.models import Avg, Count, Prefetch, Q
from django.shortcuts import get_object_or_404
from rest_framework import status, viewsets
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from django.http import StreamingHttpResponse
from rest_framework.views import APIView
from rest_framework.filters import SearchFilter, OrderingFilter
from rest_framework.exceptions import PermissionDenied

from .models import Category, Product, ProductImage
from .serializers import CategorySerializer, ProductSerializer
from .permissions import CatalogWritePermission, CategoryWritePermission
from users.access_control import has_division_access


class CategoryViewSet(viewsets.ModelViewSet):
    queryset = Category.objects.all().order_by("name")
    serializer_class = CategorySerializer
    permission_classes = [CategoryWritePermission]


class ProductViewSet(viewsets.ModelViewSet):
    # Product uses "status", not "active".
    # Confirm "active" is an actual value in your Product status choices.
    queryset = Product.objects.select_related(
        "seller", "category"
    ).annotate(
        review_count=Count("reviews", filter=Q(reviews__verified_purchase=True), distinct=True),
        average_rating=Avg("reviews__rating", filter=Q(reviews__verified_purchase=True)),
    ).prefetch_related(
        Prefetch("images", queryset=ProductImage.objects.filter(is_primary=True).only("id", "product_id"))
    ).filter(status="active")

    serializer_class = ProductSerializer
    permission_classes = [CatalogWritePermission]

    filter_backends = [SearchFilter, OrderingFilter]

    search_fields = [
        "name",
        "description",
        "sku",
        "seller__store_name",
        "category__name",
    ]

    ordering_fields = [
        "price",
        "created_at",
        "name",
        "stock_quantity",
    ]

    ordering = ["-created_at"]

    def get_queryset(self):
        qs = super().get_queryset()

        # Staff may explicitly request all products, including inactive ones.
        if (
            self.request.user.is_staff
            and self.request.query_params.get("include_inactive") == "1"
            and has_division_access(self.request.user, "shopping", "viewer")
        ):
            qs = Product.objects.select_related("seller", "category").annotate(
                review_count=Count("reviews", filter=Q(reviews__verified_purchase=True), distinct=True),
                average_rating=Avg("reviews__rating", filter=Q(reviews__verified_purchase=True)),
            ).prefetch_related(
                Prefetch("images", queryset=ProductImage.objects.filter(is_primary=True).only("id", "product_id"))
            ).all()

        seller = self.request.query_params.get("seller")
        category = self.request.query_params.get("category")
        min_price = self.request.query_params.get("min_price")
        max_price = self.request.query_params.get("max_price")

        if seller:
            qs = qs.filter(seller_id=seller)

        if category:
            qs = qs.filter(category_id=category)

        if min_price:
            qs = qs.filter(price__gte=min_price)

        if max_price:
            qs = qs.filter(price__lte=max_price)

        return qs

    def perform_create(self, serializer):
        user = self.request.user

        # Staff can create products on behalf of a supplied seller.
        if user.is_staff and not hasattr(user, "seller_profile"):
            serializer.save()
            return

        # Regular sellers must have a seller profile.
        try:
            seller = user.seller_profile
        except Exception:
            raise PermissionDenied(
                "Create a seller profile before listing products."
            )

        serializer.save(seller=seller)




class ProductImageUploadView(APIView):
    """Accept a seller image into private quarantine; never publish on upload."""

    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, product_id):
        from integrations.general_media_storage import (
            GeneralMediaStorageError,
            store_quarantined_general_media_upload,
        )
        from integrations.models import GeneralMediaAsset
        from sellers.models import SellerProfile

        if not getattr(settings, "ETG_PRODUCT_IMAGE_UPLOAD_ENABLED", False):
            return Response(
                {"detail": "Product image uploads are not enabled yet."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        if (
            not settings.ETG_MEDIA_STORAGE_ENABLED
            or not settings.ETG_MEDIA_SCAN_ENABLED
            or not getattr(settings, "ETG_MEDIA_SCAN_CLAMAV_HOST", "")
            or settings.ETG_MEDIA_IMAGE_MAX_BYTES > settings.ETG_MEDIA_SCAN_MAX_BYTES
        ):
            return Response(
                {"detail": "Private storage, a configured malware scanner and compatible image-size limits are required."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        try:
            seller = request.user.seller_profile
        except SellerProfile.DoesNotExist:
            return Response(
                {"detail": "A seller account is required to upload product images."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if seller.status != SellerProfile.Status.VERIFIED:
            return Response(
                {"detail": "Your seller account must be verified before uploading product images."},
                status=status.HTTP_403_FORBIDDEN,
            )

        product = get_object_or_404(
            Product.objects.select_related("seller"),
            pk=product_id,
            seller=seller,
        )
        if product.status != Product.Status.ACTIVE:
            return Response(
                {"detail": "Images can be uploaded only for active products."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        uploaded_file = request.FILES.get("image")
        if uploaded_file is None:
            return Response(
                {"detail": "Choose an image file to upload using the image field."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            asset = store_quarantined_general_media_upload(
                uploaded_file,
                asset_type=GeneralMediaAsset.AssetType.PRODUCT_IMAGE,
                owner=request.user,
                created_by=request.user,
                parent_type="catalog_product",
                parent_id=product.pk,
            )
        except GeneralMediaStorageError:
            return Response(
                {"detail": "Private media storage is temporarily unavailable. Please retry later."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response(
            {
                "detail": "Image received in private quarantine. It is not visible in the catalogue until malware scanning, staff moderation and release are complete.",
                "asset_id": asset.pk,
                "processing_status": asset.processing_status,
                "moderation_status": asset.moderation_status,
            },
            status=status.HTTP_202_ACCEPTED,
        )



class ProductImageAttachView(APIView):
    """Attach only a released image uploaded for this exact seller product."""

    permission_classes = [IsAuthenticated]

    def post(self, request, product_id):
        from sellers.models import SellerProfile
        from integrations.models import GeneralMediaAsset

        try:
            seller = request.user.seller_profile
        except SellerProfile.DoesNotExist:
            return Response(
                {"detail": "A seller account is required."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if seller.status != SellerProfile.Status.VERIFIED:
            return Response(
                {"detail": "Your seller account must be verified."},
                status=status.HTTP_403_FORBIDDEN,
            )
        product = get_object_or_404(
            Product.objects.select_related("seller"),
            pk=product_id,
            seller=seller,
            status=Product.Status.ACTIVE,
        )
        asset_id = request.data.get("asset_id")
        if not asset_id:
            return Response(
                {"detail": "Provide the released quarantine asset_id."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        asset = get_object_or_404(
            GeneralMediaAsset,
            pk=asset_id,
            asset_type=GeneralMediaAsset.AssetType.PRODUCT_IMAGE,
            owner=request.user,
            created_by=request.user,
            parent_type="catalog_product",
            parent_id=product.pk,
            processing_status=GeneralMediaAsset.ProcessingStatus.RELEASED,
            moderation_status=GeneralMediaAsset.ModerationStatus.APPROVED,
        )
        if not (
            asset.scanned_at and asset.moderation_reviewed_at
            and asset.released_at
            and asset.content_type in {"image/jpeg", "image/png", "image/webp"}
            and asset.storage_backend == "s3-media-quarantine"
        ):
            return Response(
                {"detail": "The image has not completed all safety and release checks."},
                status=status.HTTP_409_CONFLICT,
            )

        primary_value = request.data.get("is_primary", False)
        is_primary = str(primary_value).lower() in {"1", "true", "yes"}
        try:
            with transaction.atomic():
                if is_primary:
                    ProductImage.objects.filter(
                        product=product, is_primary=True
                    ).update(is_primary=False)
                image = ProductImage.objects.create(
                    product=product,
                    asset=asset,
                    created_by=request.user,
                    is_primary=is_primary,
                )
        except Exception:
            return Response(
                {"detail": "The image could not be attached. Check that it is released and not already in use."},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(
            {
                "detail": "Released product image attached.",
                "image_id": image.pk,
                "product_id": product.pk,
                "is_primary": image.is_primary,
            },
            status=status.HTTP_201_CREATED,
        )



class ProductImagePublicView(APIView):
    """Publicly stream only active-product images that passed every release gate."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request, product_id, image_id):
        from .public_media import (
            ProductImageDeliveryError,
            open_public_product_image,
        )
        try:
            asset, body = open_public_product_image(product_id, image_id)
        except ProductImageDeliveryError:
            return Response(
                {"detail": "Product image is not available."},
                status=status.HTTP_404_NOT_FOUND,
            )

        def stream_image():
            try:
                for chunk in body.iter_chunks(chunk_size=64 * 1024):
                    if chunk:
                        yield chunk
            finally:
                close = getattr(body, "close", None)
                if close:
                    close()

        response = StreamingHttpResponse(
            stream_image(), content_type=asset.content_type,
        )
        response["Content-Length"] = str(asset.file_size_bytes)
        response["Content-Disposition"] = "inline"
        response["Cache-Control"] = "public, max-age=60, must-revalidate"
        response["X-Content-Type-Options"] = "nosniff"
        response["Referrer-Policy"] = "no-referrer"
        response["Content-Security-Policy"] = "sandbox"
        return response
