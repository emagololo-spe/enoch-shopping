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
        )

        for route_name in routes:
            with self.subTest(route=route_name):
                response = self.client.get(reverse(route_name))
                self.assertEqual(response.status_code, 200)
                self.assertNotContains(response, "```")
