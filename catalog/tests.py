from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from sellers.models import SellerProfile

from .models import Category, Product
from .permissions import CatalogWritePermission
from .serializers import ProductSerializer


User = get_user_model()


class ProductSecurityTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="catalog-seller",
            email="catalog-seller@example.test",
            password="test-password-123",
        )
        self.seller = SellerProfile.objects.create(
            user=self.user,
            store_name="Catalog Store",
            store_slug="catalog-store",
        )
        self.category = Category.objects.create(
            name="Electronics",
            slug="electronics",
        )

    def test_seller_cannot_set_product_owner_status_or_commission(self):
        serializer = ProductSerializer(data={
            "name": "Test Phone",
            "slug": "test-phone",
            "description": "Test product",
            "category": self.category.pk,
            "seller": None,
            "sku": "TEST-PHONE-001",
            "price": "100000.00",
            "currency": "UGX",
            "commission_rate": "0.00",
            "stock_quantity": 2,
            "status": Product.Status.ACTIVE,
            "is_featured": True,
        })
        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertNotIn("seller", serializer.validated_data)
        self.assertNotIn("status", serializer.validated_data)
        self.assertNotIn("commission_rate", serializer.validated_data)
        self.assertNotIn("is_featured", serializer.validated_data)

    def test_non_staff_cannot_edit_platform_owned_product(self):
        product = Product.objects.create(
            name="Platform Phone",
            slug="platform-phone",
            category=self.category,
            seller=None,
            sku="PLATFORM-PHONE-001",
            price="100000.00",
            stock_quantity=2,
            status=Product.Status.ACTIVE,
        )
        permission = CatalogWritePermission()
        request = type("Request", (), {"method": "PATCH", "user": self.user})()
        self.assertFalse(permission.has_object_permission(request, None, product))


class ProductCataloguePresentationTests(APITestCase):
    def setUp(self):
        self.category = Category.objects.create(
            name="Presentation Electronics",
            slug="presentation-electronics",
        )
        self.product = Product.objects.create(
            name="Presentation Phone",
            slug="presentation-phone",
            category=self.category,
            sku="PRESENTATION-PHONE-001",
            price="150000.00",
            currency="UGX",
            status=Product.Status.ACTIVE,
        )

    def test_product_payload_has_image_url_field_without_exposing_unreleased_media(self):
        payload = ProductSerializer(self.product).data
        self.assertIn("primary_image_url", payload)
        self.assertIsNone(payload["primary_image_url"])
        self.assertEqual(payload["category_name"], self.category.name)

class ShoppingDivisionCatalogPermissionTests(APITestCase):
    def setUp(self):
        from django.contrib.auth.models import Group
        from users.access_control import division_group_name
        self.Group = Group
        self.division_group_name = division_group_name
        self.staff = User.objects.create_user(username="shopping-staff", is_staff=True)
        self.category = Category.objects.create(name="Shopping access", slug="shopping-access")
        self.pending = Product.objects.create(
            name="Pending listing", slug="pending-listing", category=self.category,
            sku="PENDING-LISTING-001", price="1000.00", status=Product.Status.PENDING,
        )
        self.active = Product.objects.create(
            name="Active listing", slug="active-listing", category=self.category,
            sku="ACTIVE-LISTING-001", price="2000.00", status=Product.Status.ACTIVE,
        )

    def grant(self, role):
        group, _ = self.Group.objects.get_or_create(
            name=self.division_group_name("shopping", role)
        )
        self.staff.groups.add(group)

    def test_unscoped_staff_can_browse_public_products_but_not_inactive_listings_or_write(self):
        self.client.force_authenticate(self.staff)
        public = self.client.get("/api/catalog/products/")
        self.assertEqual(public.status_code, 200)
        self.assertEqual([row["id"] for row in public.data["results"]], [self.active.pk])
        hidden = self.client.get("/api/catalog/products/?include_inactive=1")
        self.assertEqual(hidden.status_code, 200)
        self.assertEqual([row["id"] for row in hidden.data["results"]], [self.active.pk])
        denied = self.client.post("/api/catalog/products/", {
            "name": "Unapproved staff listing", "slug": "unapproved-staff-listing",
            "category": self.category.pk, "sku": "UNAPPROVED-STAFF-001", "price": "500.00",
        }, format="json")
        self.assertEqual(denied.status_code, 403)

    def test_shopping_viewer_can_review_catalogue_but_cannot_write(self):
        self.grant("viewer")
        self.client.force_authenticate(self.staff)
        response = self.client.get("/api/catalog/products/?include_inactive=1")
        self.assertEqual(response.status_code, 200)
        self.assertEqual({row["id"] for row in response.data["results"]}, {self.active.pk, self.pending.pk})
        denied = self.client.post("/api/catalog/categories/", {
            "name": "Viewer category", "slug": "viewer-category",
        }, format="json")
        self.assertEqual(denied.status_code, 403)

    def test_shopping_staff_can_create_listing_but_category_changes_need_supervisor(self):
        self.grant("staff")
        self.client.force_authenticate(self.staff)
        created = self.client.post("/api/catalog/products/", {
            "name": "ETG managed product", "slug": "etg-managed-product",
            "category": self.category.pk, "sku": "ETG-MANAGED-001", "price": "3500.00",
        }, format="json")
        self.assertEqual(created.status_code, 201)
        denied = self.client.post("/api/catalog/categories/", {
            "name": "Staff category", "slug": "staff-category",
        }, format="json")
        self.assertEqual(denied.status_code, 403)

    def test_shopping_supervisor_can_manage_categories(self):
        self.grant("supervisor")
        self.client.force_authenticate(self.staff)
        response = self.client.post("/api/catalog/categories/", {
            "name": "Supervisor category", "slug": "supervisor-category",
        }, format="json")
        self.assertEqual(response.status_code, 201)



class ProductImageAssociationTests(APITestCase):
    def setUp(self):
        from django.utils import timezone
        from integrations.models import GeneralMediaAsset
        self.user = User.objects.create_user(
            username="image-owner", email="image-owner@example.test",
            password="test-password-123",
        )
        self.other_user = User.objects.create_user(
            username="other-image-owner", email="other-image-owner@example.test",
            password="test-password-123",
        )
        self.staff = User.objects.create_user(
            username="image-staff", is_staff=True,
            password="test-password-123",
        )
        self.seller = SellerProfile.objects.create(
            user=self.user, store_name="Image Owner Store",
            store_slug="image-owner-store",
        )
        self.category = Category.objects.create(
            name="Image Association", slug="image-association",
        )
        self.product = Product.objects.create(
            name="Seller Image Product", slug="seller-image-product",
            category=self.category, seller=self.seller,
            sku="SELLER-IMAGE-001", price="12000.00",
            status=Product.Status.ACTIVE,
        )
        now = timezone.now()
        self.asset = GeneralMediaAsset.objects.create(
            asset_type=GeneralMediaAsset.AssetType.PRODUCT_IMAGE,
            storage_backend="s3-media-quarantine",
            private_object_key="media-quarantine/product-image-001",
            sha256_checksum="a" * 64,
            content_type="image/jpeg",
            file_size_bytes=1024,
            processing_status=GeneralMediaAsset.ProcessingStatus.RELEASED,
            moderation_status=GeneralMediaAsset.ModerationStatus.APPROVED,
            scanned_at=now,
            moderation_reviewed_at=now,
            released_at=now,
            owner=self.user,
            created_by=self.user,
            parent_type="catalog_product",
            parent_id=self.product.pk,
        )

    def test_seller_can_attach_only_their_released_product_image(self):
        from .models import ProductImage
        image = ProductImage.objects.create(
            product=self.product, asset=self.asset, created_by=self.user,
            is_primary=True,
        )
        self.assertEqual(image.product_id, self.product.pk)
        self.assertEqual(self.product.images.get().asset_id, self.asset.pk)

    def test_seller_cannot_attach_another_users_image(self):
        from django.core.exceptions import ValidationError
        from integrations.models import GeneralMediaAsset
        from .models import ProductImage
        self.asset.owner = self.other_user
        self.asset.save()
        with self.assertRaises(ValidationError):
            ProductImage.objects.create(
                product=self.product, asset=self.asset, created_by=self.user,
            )

    def test_image_cannot_be_reused_for_a_different_product(self):
        from django.core.exceptions import ValidationError
        from .models import ProductImage
        other_product = Product.objects.create(
            name="Second Seller Product", slug="second-seller-product",
            category=self.category, seller=self.seller,
            sku="SECOND-SELLER-IMAGE-001", price="14000.00",
            status=Product.Status.ACTIVE,
        )
        with self.assertRaises(ValidationError):
            ProductImage.objects.create(
                product=other_product, asset=self.asset, created_by=self.user,
            )

    def test_unreleased_media_cannot_be_attached(self):
        from django.core.exceptions import ValidationError
        from integrations.models import GeneralMediaAsset
        from .models import ProductImage
        self.asset.processing_status = GeneralMediaAsset.ProcessingStatus.CLEAN
        self.asset.released_at = None
        self.asset.save()
        with self.assertRaises(ValidationError):
            ProductImage.objects.create(
                product=self.product, asset=self.asset, created_by=self.user,
            )

    def test_platform_product_image_requires_staff_actor(self):
        from django.core.exceptions import ValidationError
        from .models import ProductImage
        platform_product = Product.objects.create(
            name="Platform Image Product", slug="platform-image-product",
            category=self.category, sku="PLATFORM-IMAGE-001",
            price="15000.00", status=Product.Status.ACTIVE,
        )
        self.asset.owner = None
        self.asset.parent_id = platform_product.pk
        self.asset.save()
        with self.assertRaises(ValidationError):
            ProductImage.objects.create(
                product=platform_product, asset=self.asset, created_by=self.user,
            )
        image = ProductImage.objects.create(
            product=platform_product, asset=self.asset, created_by=self.staff,
        )
        self.assertTrue(image.pk)



class ProductImageUploadAPITests(APITestCase):
    def setUp(self):
        from sellers.models import SellerProfile
        self.user = User.objects.create_user(
            username="verified-image-seller",
            email="verified-image-seller@example.test",
            password="test-password-123",
        )
        self.seller = SellerProfile.objects.create(
            user=self.user,
            store_name="Verified Image Store",
            store_slug="verified-image-store",
            status=SellerProfile.Status.VERIFIED,
        )
        self.category = Category.objects.create(
            name="Image Upload API", slug="image-upload-api",
        )
        self.product = Product.objects.create(
            name="Upload Test Product", slug="upload-test-product",
            category=self.category, seller=self.seller,
            sku="UPLOAD-TEST-001", price="25000.00",
            status=Product.Status.ACTIVE,
        )
        self.url = f"/api/catalog/products/{self.product.pk}/images/upload/"
        self.client.force_authenticate(self.user)

    def test_upload_is_disabled_by_default(self):
        from django.test import override_settings
        from integrations.models import GeneralMediaAsset
        with override_settings(
            ETG_PRODUCT_IMAGE_UPLOAD_ENABLED=False,
            ETG_MEDIA_STORAGE_ENABLED=True,
            ETG_MEDIA_SCAN_ENABLED=True,
            ETG_MEDIA_SCAN_CLAMAV_HOST="clamav",
        ):
            response = self.client.post(self.url, {}, format="multipart")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(GeneralMediaAsset.objects.count(), 0)

    def test_upload_requires_storage_and_scanning_configuration(self):
        from django.test import override_settings
        with override_settings(
            ETG_PRODUCT_IMAGE_UPLOAD_ENABLED=True,
            ETG_MEDIA_STORAGE_ENABLED=True,
            ETG_MEDIA_SCAN_ENABLED=False,
        ):
            response = self.client.post(self.url, {}, format="multipart")
        self.assertEqual(response.status_code, 503)
        self.assertIn("Private storage", response.data["detail"])

    def test_upload_requires_a_configured_scanner_host(self):
        from django.test import override_settings
        with override_settings(
            ETG_PRODUCT_IMAGE_UPLOAD_ENABLED=True,
            ETG_MEDIA_STORAGE_ENABLED=True,
            ETG_MEDIA_SCAN_ENABLED=True,
            ETG_MEDIA_SCAN_CLAMAV_HOST="",
        ):
            response = self.client.post(self.url, {}, format="multipart")
        self.assertEqual(response.status_code, 503)
        self.assertIn("configured malware scanner", response.data["detail"])

    def test_unverified_seller_cannot_upload(self):
        from django.test import override_settings
        from sellers.models import SellerProfile
        self.seller.status = SellerProfile.Status.PENDING
        self.seller.save()
        with override_settings(
            ETG_PRODUCT_IMAGE_UPLOAD_ENABLED=True,
            ETG_MEDIA_STORAGE_ENABLED=True,
            ETG_MEDIA_SCAN_ENABLED=True,
            ETG_MEDIA_SCAN_CLAMAV_HOST="clamav",
        ):
            response = self.client.post(self.url, {}, format="multipart")
        self.assertEqual(response.status_code, 403)
        self.assertIn("verified", response.data["detail"])

    def test_seller_cannot_upload_to_another_sellers_product(self):
        from django.test import override_settings
        from sellers.models import SellerProfile
        other = User.objects.create_user(
            username="other-upload-seller", password="test-password-123",
        )
        other_seller = SellerProfile.objects.create(
            user=other, store_name="Other Upload Store",
            store_slug="other-upload-store",
            status=SellerProfile.Status.VERIFIED,
        )
        other_product = Product.objects.create(
            name="Other Seller Product", slug="other-seller-product",
            category=self.category, seller=other_seller,
            sku="OTHER-UPLOAD-001", price="30000.00",
            status=Product.Status.ACTIVE,
        )
        with override_settings(
            ETG_PRODUCT_IMAGE_UPLOAD_ENABLED=True,
            ETG_MEDIA_STORAGE_ENABLED=True,
            ETG_MEDIA_SCAN_ENABLED=True,
            ETG_MEDIA_SCAN_CLAMAV_HOST="clamav",
        ):
            response = self.client.post(
                f"/api/catalog/products/{other_product.pk}/images/upload/",
                {}, format="multipart",
            )
        self.assertEqual(response.status_code, 404)

    def test_upload_is_accepted_only_into_quarantine_and_returns_no_storage_key(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings
        from integrations.models import GeneralMediaAsset
        uploaded = SimpleUploadedFile(
            "phone.png", b"\x89PNG\r\n\x1a\n" + b"0" * 24,
            content_type="image/png",
        )
        quarantined = SimpleNamespace(
            pk=987,
            processing_status=GeneralMediaAsset.ProcessingStatus.QUEUED,
            moderation_status=GeneralMediaAsset.ModerationStatus.PENDING,
        )
        with override_settings(
            ETG_PRODUCT_IMAGE_UPLOAD_ENABLED=True,
            ETG_MEDIA_STORAGE_ENABLED=True,
            ETG_MEDIA_SCAN_ENABLED=True,
            ETG_MEDIA_SCAN_CLAMAV_HOST="clamav",
        ), patch(
            "integrations.general_media_storage.store_quarantined_general_media_upload",
            return_value=quarantined,
        ) as store:
            response = self.client.post(
                self.url, {"image": uploaded}, format="multipart",
            )
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.data["asset_id"], 987)
        self.assertEqual(response.data["processing_status"], "queued")
        self.assertNotIn("private_object_key", response.data)
        self.assertNotIn("url", response.data)
        store.assert_called_once()
        self.assertEqual(
            store.call_args.kwargs["asset_type"],
            GeneralMediaAsset.AssetType.PRODUCT_IMAGE,
        )
        self.assertEqual(store.call_args.kwargs["owner"], self.user)
        self.assertEqual(store.call_args.kwargs["parent_type"], "catalog_product")
        self.assertEqual(store.call_args.kwargs["parent_id"], self.product.pk)



class ProductImageAttachAPITests(APITestCase):
    def setUp(self):
        from django.utils import timezone
        from integrations.models import GeneralMediaAsset
        self.user = User.objects.create_user(
            username="attach-image-seller", password="test-password-123",
        )
        self.seller = SellerProfile.objects.create(
            user=self.user, store_name="Attach Image Store",
            store_slug="attach-image-store",
            status=SellerProfile.Status.VERIFIED,
        )
        self.category = Category.objects.create(
            name="Attach Image Category", slug="attach-image-category",
        )
        self.product = Product.objects.create(
            name="Attach Image Product", slug="attach-image-product",
            category=self.category, seller=self.seller,
            sku="ATTACH-IMAGE-001", price="10000.00",
            status=Product.Status.ACTIVE,
        )
        now = timezone.now()
        self.asset = GeneralMediaAsset.objects.create(
            asset_type=GeneralMediaAsset.AssetType.PRODUCT_IMAGE,
            storage_backend="s3-media-quarantine",
            private_object_key="media-quarantine/attach-image",
            sha256_checksum="b" * 64, content_type="image/jpeg",
            file_size_bytes=1024,
            processing_status=GeneralMediaAsset.ProcessingStatus.RELEASED,
            moderation_status=GeneralMediaAsset.ModerationStatus.APPROVED,
            scanned_at=now, moderation_reviewed_at=now, released_at=now,
            owner=self.user, created_by=self.user,
            parent_type="catalog_product", parent_id=self.product.pk,
        )
        self.client.force_authenticate(self.user)
        self.url = f"/api/catalog/products/{self.product.pk}/images/attach/"

    def test_seller_can_attach_released_image_for_their_product(self):
        response = self.client.post(
            self.url, {"asset_id": self.asset.pk, "is_primary": True},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(self.product.images.get().is_primary)

    def test_seller_cannot_attach_asset_uploaded_for_another_product(self):
        other_product = Product.objects.create(
            name="Other Attach Product", slug="other-attach-product",
            category=self.category, seller=self.seller,
            sku="ATTACH-IMAGE-002", price="11000.00",
            status=Product.Status.ACTIVE,
        )
        response = self.client.post(
            f"/api/catalog/products/{other_product.pk}/images/attach/",
            {"asset_id": self.asset.pk}, format="json",
        )
        self.assertEqual(response.status_code, 404)

    def test_seller_cannot_attach_unreleased_asset(self):
        from integrations.models import GeneralMediaAsset
        self.asset.processing_status = GeneralMediaAsset.ProcessingStatus.CLEAN
        self.asset.released_at = None
        self.asset.save()
        response = self.client.post(
            self.url, {"asset_id": self.asset.pk}, format="json",
        )
        self.assertEqual(response.status_code, 404)



class ProductImagePublicDeliveryTests(APITestCase):
    def setUp(self):
        from django.utils import timezone
        from integrations.models import GeneralMediaAsset
        from .models import ProductImage
        self.user = User.objects.create_user(
            username="public-image-owner", password="test-password-123",
        )
        self.seller = SellerProfile.objects.create(
            user=self.user, store_name="Public Image Store",
            store_slug="public-image-store",
            status=SellerProfile.Status.VERIFIED,
        )
        self.category = Category.objects.create(
            name="Public Image Category", slug="public-image-category",
        )
        self.product = Product.objects.create(
            name="Public Image Product", slug="public-image-product",
            category=self.category, seller=self.seller,
            sku="PUBLIC-IMAGE-001", price="12000.00",
            status=Product.Status.ACTIVE,
        )
        now = timezone.now()
        self.asset = GeneralMediaAsset.objects.create(
            asset_type=GeneralMediaAsset.AssetType.PRODUCT_IMAGE,
            storage_backend="s3-media-quarantine",
            private_object_key="media-quarantine/public-image",
            sha256_checksum="c" * 64, content_type="image/png",
            file_size_bytes=16,
            processing_status=GeneralMediaAsset.ProcessingStatus.RELEASED,
            moderation_status=GeneralMediaAsset.ModerationStatus.APPROVED,
            scanned_at=now, moderation_reviewed_at=now, released_at=now,
            owner=self.user, created_by=self.user,
            parent_type="catalog_product", parent_id=self.product.pk,
        )
        self.image = ProductImage.objects.create(
            product=self.product, asset=self.asset, created_by=self.user,
            is_primary=True,
        )
        self.url = (
            f"/api/catalog/products/{self.product.pk}/images/{self.image.pk}/"
        )

    def test_public_endpoint_streams_only_the_verified_image_service_result(self):
        from io import BytesIO
        from types import SimpleNamespace
        from unittest.mock import patch

        class Body:
            def __init__(self):
                self.stream = BytesIO(b"approved-image")
                self.closed = False
            def iter_chunks(self, chunk_size):
                yield self.stream.read()
            def close(self):
                self.closed = True

        body = Body()
        asset = SimpleNamespace(
            content_type="image/png", file_size_bytes=14,
        )
        with patch(
            "catalog.public_media.open_public_product_image",
            return_value=(asset, body),
        ) as deliver:
            response = self.client.get(self.url)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(b"".join(response.streaming_content), b"approved-image")
        deliver.assert_called_once_with(self.product.pk, self.image.pk)
        self.assertEqual(response["Content-Type"], "image/png")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response["Referrer-Policy"], "no-referrer")
        self.assertIn("sandbox", response["Content-Security-Policy"])
        self.assertNotIn("private_object_key", response.headers)

    def test_public_endpoint_returns_not_found_when_delivery_gate_fails(self):
        from unittest.mock import patch
        from .public_media import ProductImageDeliveryError
        with patch(
            "catalog.public_media.open_public_product_image",
            side_effect=ProductImageDeliveryError("private internal detail"),
        ):
            response = self.client.get(self.url)
        self.assertEqual(response.status_code, 404)
        self.assertNotIn("private internal detail", response.content.decode())

    def test_public_delivery_service_rejects_inactive_product(self):
        from .public_media import (
            ProductImageDeliveryError, open_public_product_image,
        )
        self.product.status = Product.Status.ARCHIVED
        self.product.save(update_fields=["status"])
        with self.assertRaises(ProductImageDeliveryError):
            open_public_product_image(self.product.pk, self.image.pk)

    def test_public_delivery_service_rejects_unreleased_asset(self):
        from integrations.models import GeneralMediaAsset
        from .public_media import (
            ProductImageDeliveryError, open_public_product_image,
        )
        self.asset.processing_status = GeneralMediaAsset.ProcessingStatus.CLEAN
        self.asset.released_at = None
        self.asset.save()
        with self.assertRaises(ProductImageDeliveryError):
            open_public_product_image(self.product.pk, self.image.pk)


    def test_public_delivery_verifies_private_object_integrity_before_streaming(self):
        from io import BytesIO
        from unittest.mock import Mock, patch
        from django.test import override_settings
        from .public_media import open_public_product_image

        body = BytesIO(b"approved-public-image")
        client = Mock()
        client.head_object.return_value = {
            "ContentLength": self.asset.file_size_bytes,
            "Metadata": {"sha256": self.asset.sha256_checksum},
            "ETag": '"safe-etag"',
        }
        client.get_object.return_value = {"Body": body}
        with override_settings(ETG_MEDIA_STORAGE_BUCKET="test-private-bucket"), patch(
            "catalog.public_media._build_s3_client", return_value=client,
        ), patch(
            "catalog.public_media.verify_general_media_storage",
            return_value={"ready": True},
        ):
            asset, returned_body = open_public_product_image(
                self.product.pk, self.image.pk,
            )
        self.assertEqual(asset.pk, self.asset.pk)
        self.assertIs(returned_body, body)
        client.head_object.assert_called_once_with(
            Bucket="test-private-bucket",
            Key="media-quarantine/public-image",
        )
        client.get_object.assert_called_once_with(
            Bucket="test-private-bucket",
            Key="media-quarantine/public-image",
            IfMatch='"safe-etag"',
        )

    def test_public_delivery_fails_closed_for_corrupt_or_unapproved_asset_metadata(self):
        from integrations.models import GeneralMediaAsset
        from .public_media import (
            ProductImageDeliveryError, open_public_product_image,
        )

        unsafe_values = (
            ("private_object_key", "media-quarantine/../private/secret"),
            ("private_object_key", "/media-quarantine/absolute-key"),
            ("content_type", "text/html"),
            ("moderation_status", GeneralMediaAsset.ModerationStatus.PENDING),
            ("sha256_checksum", "not-a-sha256-checksum"),
            ("file_size_bytes", 0),
        )
        for field, value in unsafe_values:
            with self.subTest(field=field, value=value):
                original = getattr(self.asset, field)
                setattr(self.asset, field, value)
                self.asset.save(update_fields=[field])
                with self.assertRaises(ProductImageDeliveryError):
                    open_public_product_image(self.product.pk, self.image.pk)
                setattr(self.asset, field, original)
                self.asset.save(update_fields=[field])

