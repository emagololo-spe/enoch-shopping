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

    def test_checkout_is_truthfully_disabled_until_order_creation_exists(self):
        response = self.client.get(reverse("storefront:checkout"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="placeOrderButton"')
        self.assertContains(response, "Checkout is not available yet")
        self.assertContains(response, "Orders cannot be placed")
        self.assertContains(response, "disabled")
        self.assertNotContains(response, "window.location.href =")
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
