from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from .models import DeliveryPartnerApplication

User = get_user_model()


class DeliveryPartnerApplicationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="courier-applicant", email="courier-applicant@example.test", password="Strong-test-pass-123")
        self.owner = User.objects.create_superuser(username="courier-owner", email="courier-owner@example.test", password="Strong-test-pass-123")
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.url = "/api/shipping/delivery-partners/applications/"
        self.payload = {"full_name": "Test Delivery Partner", "phone": "+256700000001", "transport_mode": "motorcycle", "service_area": "Kampala", "licence_number": "UG-TEST-123", "vehicle_registration": "UXX 123A", "terms_accepted": True}

    def test_authenticated_user_can_apply_and_application_starts_pending(self):
        response = self.client.post(self.url, self.payload, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["status"], DeliveryPartnerApplication.Status.PENDING)
        self.assertEqual(DeliveryPartnerApplication.objects.get().user, self.user)

    def test_user_cannot_submit_second_application(self):
        self.client.post(self.url, self.payload, format="json")
        response = self.client.post(self.url, self.payload, format="json")
        self.assertEqual(response.status_code, 409)

    def test_motor_vehicle_requires_licence_and_registration(self):
        payload = {**self.payload, "licence_number": "", "vehicle_registration": ""}
        response = self.client.post(self.url, payload, format="json")
        self.assertEqual(response.status_code, 400)

    def test_terms_must_be_accepted(self):
        response = self.client.post(self.url, {**self.payload, "terms_accepted": False}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_application_is_private_to_applicant(self):
        self.client.post(self.url, self.payload, format="json")
        other = User.objects.create_user(username="other-courier", email="other-courier@example.test", password="Strong-test-pass-123")
        self.client.force_authenticate(other)
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_only_group_owner_can_approve(self):
        application = DeliveryPartnerApplication.objects.create(user=self.user, full_name="Test Delivery Partner", phone="+256700000001", transport_mode="bicycle", service_area="Kampala", terms_accepted=True)
        response = self.client.post(f"{self.url}{application.pk}/review/", {"decision": "approve"}, format="json")
        self.assertEqual(response.status_code, 403)
        self.client.force_authenticate(self.owner)
        response = self.client.post(f"{self.url}{application.pk}/review/", {"decision": "approve", "note": "Identity checked"}, format="json")
        self.assertEqual(response.status_code, 200)
        application.refresh_from_db()
        self.assertEqual(application.status, DeliveryPartnerApplication.Status.APPROVED)
        self.assertEqual(application.reviewed_by, self.owner)

    def test_inactive_applicant_cannot_read_or_submit_application(self):
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])
        self.assertEqual(self.client.get(self.url).status_code, 403)
        response = self.client.post(self.url, self.payload, format="json")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(DeliveryPartnerApplication.objects.count(), 0)

    def test_inactive_group_owner_cannot_review_application(self):
        application = DeliveryPartnerApplication.objects.create(
            user=self.user, full_name="Test Delivery Partner",
            phone="+256700000001", transport_mode="bicycle",
            service_area="Kampala", terms_accepted=True,
        )
        self.owner.is_active = False
        self.owner.save(update_fields=["is_active"])
        self.client.force_authenticate(self.owner)
        response = self.client.post(
            f"{self.url}{application.pk}/review/",
            {"decision": "approve", "note": "Reviewed"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        application.refresh_from_db()
        self.assertEqual(application.status, DeliveryPartnerApplication.Status.PENDING)
        self.assertIsNone(application.reviewed_by_id)

    def test_review_rejects_non_text_and_control_character_input(self):
        application = DeliveryPartnerApplication.objects.create(
            user=self.user, full_name="Test Delivery Partner",
            phone="+256700000001", transport_mode="bicycle",
            service_area="Kampala", terms_accepted=True,
        )
        self.client.force_authenticate(self.owner)
        for payload in (
            {"decision": ["approve"], "note": "Reviewed"},
            {"decision": "approve", "note": ["Reviewed"]},
            {"decision": None, "note": "Reviewed"},
            {"decision": "approve", "note": None},
            {"decision": "approve", "note": "Reviewed" + chr(10) + "with hidden control"},
        ):
            with self.subTest(payload=payload):
                response = self.client.post(
                    f"{self.url}{application.pk}/review/", payload, format="json"
                )
                self.assertEqual(response.status_code, 400, response.data)
                application.refresh_from_db()
                self.assertEqual(application.status, DeliveryPartnerApplication.Status.PENDING)
                self.assertIsNone(application.reviewed_by_id)

    def test_rejected_application_requires_reason(self):
        application = DeliveryPartnerApplication.objects.create(user=self.user, full_name="Test Delivery Partner", phone="+256700000001", transport_mode="bicycle", service_area="Kampala", terms_accepted=True)
        self.client.force_authenticate(self.owner)
        response = self.client.post(f"{self.url}{application.pk}/review/", {"decision": "reject", "note": "no"}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_application_rejects_control_characters_in_personal_details(self):
        for field, value in (
            ("full_name", "Test" + chr(10) + "Partner"),
            ("service_area", "Kampala" + chr(0)),
            ("licence_number", "LIC" + chr(9) + "123"),
            ("vehicle_registration", "UXX" + chr(127) + "123A"),
        ):
            with self.subTest(field=field):
                response = self.client.post(self.url, {**self.payload, field: value}, format="json")
                self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(DeliveryPartnerApplication.objects.count(), 0)

    def test_application_phone_requires_ascii_digits_and_standard_punctuation(self):
        for phone in ("+٢٥٦٧٠٠٠٠٠٠٠١", "+25670000000" + chr(10) + "1", "+25670000000X"):
            with self.subTest(phone=phone):
                response = self.client.post(self.url, {**self.payload, "phone": phone}, format="json")
                self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(DeliveryPartnerApplication.objects.count(), 0)

    def test_application_normalizes_name_and_service_area_whitespace(self):
        response = self.client.post(
            self.url,
            {**self.payload, "full_name": "  Test   Delivery Partner  ", "service_area": "  Kampala   Central "},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        application = DeliveryPartnerApplication.objects.get(user=self.user)
        self.assertEqual(application.full_name, "Test Delivery Partner")
        self.assertEqual(application.service_area, "Kampala Central")
