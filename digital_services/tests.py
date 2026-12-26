from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import ServiceOffering, ServiceRequest


class DigitalServicesTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.customer = User.objects.create_user(
            username="service-customer", email="service-customer@digital.test", password="strong-pass-123"
        )
        self.other = User.objects.create_user(
            username="other-customer", email="other-customer@digital.test", password="strong-pass-123"
        )
        self.active = ServiceOffering.objects.create(
            title="Website Development", slug="website-development",
            summary="Responsive business websites.", is_active=True,
        )
        self.draft = ServiceOffering.objects.create(
            title="Private Draft Service", slug="private-draft-service",
            summary="Not yet offered.", is_active=False,
        )

    def test_catalog_shows_only_active_offerings(self):
        response = self.client.get(reverse("digital_services:catalog"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Website Development")
        self.assertNotContains(response, "Private Draft Service")

    def test_inactive_offering_detail_is_hidden(self):
        response = self.client.get(reverse("digital_services:detail", args=[self.draft.slug]))
        self.assertEqual(response.status_code, 404)

    def test_service_request_requires_authenticated_post(self):
        url = reverse("digital_services:request", args=[self.active.slug])
        self.assertEqual(self.client.post(url, {"project_title": "My site", "requirements": "Build a site"}).status_code, 302)
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(url).status_code, 405)
        response = self.client.post(url, {"project_title": "My site", "requirements": "Build a site"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(ServiceRequest.objects.filter(customer=self.customer, offering=self.active).count(), 1)

    def test_invalid_contact_email_is_rejected(self):
        self.client.force_login(self.customer)
        response = self.client.post(
            reverse("digital_services:request", args=[self.active.slug]),
            {"project_title": "My site", "requirements": "Build a site", "contact_email": "not-an-email"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(ServiceRequest.objects.count(), 0)

    def test_customer_enquiry_rate_limit(self):
        self.client.force_login(self.customer)
        for number in range(5):
            ServiceRequest.objects.create(
                customer=self.customer, offering=self.active,
                project_title=f"Project {number}", requirements="Test request",
            )
        response = self.client.post(
            reverse("digital_services:request", args=[self.active.slug]),
            {"project_title": "Sixth project", "requirements": "Test request"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(ServiceRequest.objects.filter(customer=self.customer).count(), 5)

    def test_customer_requests_are_private_and_status_is_staff_managed(self):
        own = ServiceRequest.objects.create(
            customer=self.customer, offering=self.active, project_title="My website", requirements="Build a shop"
        )
        ServiceRequest.objects.create(
            customer=self.other, offering=self.active, project_title="Other project", requirements="Private details"
        )
        self.client.force_login(self.customer)
        response = self.client.get(reverse("digital_services:my_requests"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "My website")
        self.assertNotContains(response, "Other project")
        self.assertNotContains(response, "Private details")
        self.assertEqual(own.status, ServiceRequest.Status.SUBMITTED)
