from django.test import SimpleTestCase

from .product_registry import product_integration_registry, registered_capabilities


class ETGProductIntegrationRegistryTests(SimpleTestCase):
    def test_every_catalogued_product_is_listed_once(self):
        rows = product_integration_registry()
        slugs = [row["slug"] for row in rows]
        self.assertEqual(len(slugs), len(set(slugs)))
        self.assertEqual(len(rows), 15)

    def test_only_explicitly_registered_capabilities_are_exposed(self):
        capabilities = registered_capabilities()
        self.assertEqual(
            [item["name"] for item in capabilities],
            ["marketplace.catalogue.search"],
        )
        self.assertEqual(capabilities[0]["product"], "enock-shopping")
        self.assertEqual(capabilities[0]["risk"], "read_only_public_data")

    def test_product_registry_does_not_claim_unimplemented_products_have_apis(self):
        rows = {row["slug"]: row for row in product_integration_registry()}
        self.assertEqual(
            [item["name"] for item in rows["enock-shopping"]["capabilities"]],
            ["marketplace.catalogue.search"],
        )
        self.assertEqual(rows["finance-payments"]["capabilities"], [])
        self.assertEqual(rows["developer-platform"]["capabilities"], [])

    def test_registry_returns_defensive_capability_copies(self):
        first = registered_capabilities()
        first[0]["input"]["query"] = "modified"
        self.assertEqual(
            registered_capabilities()[0]["input"]["query"],
            "string (2-120 characters)",
        )
