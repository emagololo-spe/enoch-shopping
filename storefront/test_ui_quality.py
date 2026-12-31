from django.test import TestCase
from django.urls import reverse


class StorefrontTemplateQualityTests(TestCase):
    def test_shared_layout_has_a_keyboard_skip_link(self):
        response = self.client.get(reverse("storefront:home"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'href="#main-content"')
        self.assertContains(response, 'id="main-content"')

    def test_core_storefront_templates_do_not_render_markdown_fences(self):
        routes = (
            "storefront:home",
            "storefront:cart",
            "storefront:login",
            "storefront:checkout",
            "storefront:payment",
            "storefront:account",
            "storefront:wishlist",
        )

        for route_name in routes:
            with self.subTest(route=route_name):
                response = self.client.get(reverse(route_name))
                self.assertEqual(response.status_code, 200)
                self.assertNotContains(response, "```")

    def test_checkout_exposes_cash_on_delivery_and_keeps_online_payments_gated(self):
        response = self.client.get(reverse("storefront:checkout"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="placeOrderButton"')
        self.assertContains(response, 'value="cash_on_delivery"')
        self.assertContains(response, "/api/orders/checkout/")
        self.assertContains(response, "Only Cash on Delivery is currently available")
        self.assertContains(response, "sandbox and security checks")
        self.assertNotContains(response, "Continue to Payment")

    def test_account_page_does_not_link_profile_management_to_itself(self):
        response = self.client.get(reverse("storefront:account"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Profile editing is not available yet")
        self.assertNotContains(response, 'href="/account/"')

    def test_seller_directory_uses_marketplace_product_branding(self):
        response = self.client.get(reverse("storefront:sellers"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ENOCK SHOPPING MARKETPLACE")
        self.assertNotContains(response, "ETG MARKETPLACE")

    def test_product_detail_has_a_keyboard_skip_link(self):
        from catalog.models import Category, Product

        category = Category.objects.create(
            name="UI Test Category",
            slug="ui-test-category",
        )
        product = Product.objects.create(
            name="UI Test Product",
            slug="ui-test-product",
            sku="UI-TEST-PRODUCT-001",
            category=category,
            price="1000.00",
            currency="UGX",
            stock_quantity=1,
            status=Product.Status.ACTIVE,
        )
        response = self.client.get(
            reverse("storefront:product_detail", args=[product.slug])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'href="#product-main"')
        self.assertContains(response, 'id="product-main"')

    def test_product_detail_labels_missing_product_photo_honestly(self):
        from catalog.models import Category, Product

        category = Category.objects.create(
            name="Photo Test Category",
            slug="photo-test-category",
        )
        product = Product.objects.create(
            name="Photo Test Product",
            slug="photo-test-product",
            sku="PHOTO-TEST-PRODUCT-001",
            category=category,
            price="1000.00",
            currency="UGX",
            status=Product.Status.ACTIVE,
        )
        response = self.client.get(
            reverse("storefront:product_detail", args=[product.slug])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'aria-label="Product photo unavailable"')
        self.assertContains(response, "Product photo not available yet")

    def test_wishlist_page_exposes_loading_empty_error_and_product_states(self):
        response = self.client.get(reverse("storefront:wishlist"))

        self.assertEqual(response.status_code, 200)
        for element_id in (
            "wishlistLoading",
            "wishlistEmpty",
            "wishlistError",
            "wishlistProductTemplate",
            "clearWishlistButton",
        ):
            with self.subTest(element_id=element_id):
                self.assertContains(response, f'id="{element_id}"')



    def test_product_detail_uses_released_primary_image_delivery_route(self):
        from django.utils import timezone
        from django.contrib.auth import get_user_model
        from integrations.models import GeneralMediaAsset
        from catalog.models import Category, Product, ProductImage
        from sellers.models import SellerProfile
        User = get_user_model()
        user = User.objects.create_user(
            username="ui-image-seller", password="test-password-123",
        )
        seller = SellerProfile.objects.create(
            user=user, store_name="UI Image Store", store_slug="ui-image-store",
            status=SellerProfile.Status.VERIFIED,
        )
        category = Category.objects.create(
            name="UI Image Category", slug="ui-image-category",
        )
        product = Product.objects.create(
            name="UI Image Product", slug="ui-image-product",
            sku="UI-IMAGE-PRODUCT-001", category=category, seller=seller,
            price="2000.00", currency="UGX", status=Product.Status.ACTIVE,
        )
        now = timezone.now()
        asset = GeneralMediaAsset.objects.create(
            asset_type=GeneralMediaAsset.AssetType.PRODUCT_IMAGE,
            storage_backend="s3-media-quarantine",
            private_object_key="media-quarantine/ui-image",
            sha256_checksum="d" * 64, content_type="image/webp",
            file_size_bytes=2048,
            processing_status=GeneralMediaAsset.ProcessingStatus.RELEASED,
            moderation_status=GeneralMediaAsset.ModerationStatus.APPROVED,
            scanned_at=now, moderation_reviewed_at=now, released_at=now,
            owner=user, created_by=user,
            parent_type="catalog_product", parent_id=product.pk,
        )
        image = ProductImage.objects.create(
            product=product, asset=asset, created_by=user, is_primary=True,
        )
        response = self.client.get(
            reverse("storefront:product_detail", args=[product.slug])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            f'src="/api/catalog/products/{product.pk}/images/{image.pk}/"',
        )
        self.assertContains(response, 'alt="UI Image Product"')
        self.assertContains(response, "data-product-image")
        self.assertContains(response, "Product photo not available yet")
        self.assertNotIn('aria-label="Product photo unavailable"', response.content.decode())
