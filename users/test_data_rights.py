from unittest.mock import Mock

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.test.client import RequestFactory
from django.urls import reverse

from .admin import CustomerDataRightsRequestAdmin
from .models import CustomerDataRightsEvent, CustomerDataRightsRequest


User = get_user_model()


class CustomerPrivacyCentreTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            username="privacy-customer", email="privacy-customer@example.test",
            password="Strong-test-password-123",
        )
        self.other_customer = User.objects.create_user(
            username="privacy-other", email="privacy-other@example.test",
            password="Strong-test-password-123",
        )
        self.staff = User.objects.create_superuser(
            username="privacy-owner", email="privacy-owner@example.test",
            password="Strong-test-password-123",
        )

    def test_privacy_centre_requires_login(self):
        response = self.client.get(reverse("customer_privacy_centre"))
        self.assertEqual(response.status_code, 302)

    def test_customer_can_submit_and_track_own_request(self):
        self.client.force_login(self.customer)
        response = self.client.post(reverse("customer_privacy_centre"), {
            "request_type": CustomerDataRightsRequest.RequestType.ACCESS,
            "affected_data": "Profile and order history",
            "description": "Please explain what personal data is held about me.",
        })
        self.assertRedirects(response, reverse("customer_privacy_centre"))
        item = CustomerDataRightsRequest.objects.get(requester=self.customer)
        self.assertEqual(item.status, CustomerDataRightsRequest.Status.RECEIVED)
        self.assertEqual(item.events.count(), 1)
        self.assertEqual(item.events.first().actor, self.customer)
        self.assertContains(self.client.get(reverse("customer_privacy_centre")), f"Request #{item.pk}")

    def test_customer_cannot_see_another_users_request(self):
        CustomerDataRightsRequest.objects.create(
            requester=self.other_customer,
            request_type=CustomerDataRightsRequest.RequestType.ACCESS,
            description="Private request belonging to another user.",
        )
        self.client.force_login(self.customer)
        response = self.client.get(reverse("customer_privacy_centre"))
        self.assertNotContains(response, "Private request belonging to another user.")

    def test_invalid_request_type_is_rejected(self):
        self.client.force_login(self.customer)
        self.client.post(reverse("customer_privacy_centre"), {
            "request_type": "erase_everyone",
            "description": "Invalid request type",
        })
        self.assertEqual(CustomerDataRightsRequest.objects.count(), 0)

    def test_customer_can_withdraw_only_new_request(self):
        item = CustomerDataRightsRequest.objects.create(
            requester=self.customer,
            request_type=CustomerDataRightsRequest.RequestType.CORRECTION,
            description="Please correct my profile name.",
        )
        self.client.force_login(self.customer)
        response = self.client.post(
            reverse("withdraw_customer_privacy_request", args=[item.pk])
        )
        self.assertRedirects(response, reverse("customer_privacy_centre"))
        item.refresh_from_db()
        self.assertEqual(item.status, CustomerDataRightsRequest.Status.WITHDRAWN)
        self.assertEqual(item.events.count(), 1)

    def test_customer_cannot_withdraw_request_already_under_review(self):
        item = CustomerDataRightsRequest.objects.create(
            requester=self.customer,
            request_type=CustomerDataRightsRequest.RequestType.DELETION,
            description="Please review my deletion request.",
            status=CustomerDataRightsRequest.Status.REVIEWING,
        )
        self.client.force_login(self.customer)
        self.client.post(reverse("withdraw_customer_privacy_request", args=[item.pk]))
        item.refresh_from_db()
        self.assertEqual(item.status, CustomerDataRightsRequest.Status.REVIEWING)

    def test_request_history_is_append_only(self):
        item = CustomerDataRightsRequest.objects.create(
            requester=self.customer,
            request_type=CustomerDataRightsRequest.RequestType.ACCESS,
            description="Access request.",
        )
        event = CustomerDataRightsEvent.objects.create(
            request=item, actor=self.customer, new_status=item.status,
        )
        with self.assertRaises(ValidationError):
            event.save()
        with self.assertRaises(ValidationError):
            event.delete()

    def test_staff_status_change_creates_audit_event(self):
        item = CustomerDataRightsRequest.objects.create(
            requester=self.customer,
            request_type=CustomerDataRightsRequest.RequestType.ACCESS,
            description="Access request.",
        )
        request = RequestFactory().post("/")
        request.user = self.staff
        item.status = CustomerDataRightsRequest.Status.REVIEWING
        item.staff_note = "Identity review started."
        form = Mock(changed_data=["status", "staff_note"])
        model_admin = CustomerDataRightsRequestAdmin(CustomerDataRightsRequest, admin.site)
        model_admin.save_model(request, item, form, change=True)
        event = item.events.latest("occurred_at")
        self.assertEqual(event.previous_status, CustomerDataRightsRequest.Status.RECEIVED)
        self.assertEqual(event.new_status, CustomerDataRightsRequest.Status.REVIEWING)
        self.assertEqual(event.actor, self.staff)
        self.assertEqual(item.assigned_to, self.staff)

    def test_deletion_request_does_not_automatically_delete_account(self):
        self.client.force_login(self.customer)
        self.client.post(reverse("customer_privacy_centre"), {
            "request_type": CustomerDataRightsRequest.RequestType.DELETION,
            "description": "I request deletion of my account.",
        })
        self.assertTrue(User.objects.filter(pk=self.customer.pk).exists())
        self.assertEqual(
            CustomerDataRightsRequest.objects.get(requester=self.customer).status,
            CustomerDataRightsRequest.Status.RECEIVED,
        )


class CustomerPrivacyNotificationTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            username="privacy-notify-customer", email="privacy-notify@example.test",
            password="Strong-test-password-123",
        )
        self.staff = User.objects.create_superuser(
            username="privacy-notify-staff", email="privacy-notify-staff@example.test",
            password="Strong-test-password-123",
        )

    def test_submission_creates_private_in_app_notification(self):
        from notifications.models import Notification
        self.client.force_login(self.customer)
        self.client.post(reverse("customer_privacy_centre"), {
            "request_type": CustomerDataRightsRequest.RequestType.ACCESS,
            "description": "Please provide a copy of my profile data.",
        })
        notification = Notification.objects.get(user=self.customer)
        self.assertEqual(notification.related_type, "privacy_request")
        self.assertEqual(notification.kind, "privacy_request")
        self.assertIn("received", notification.message.lower())
        self.assertNotIn("Please provide a copy", notification.message)

    def test_staff_status_change_notifies_customer_without_private_note(self):
        from notifications.models import Notification
        item = CustomerDataRightsRequest.objects.create(
            requester=self.customer,
            request_type=CustomerDataRightsRequest.RequestType.ACCESS,
            description="Sensitive private description.",
        )
        request = RequestFactory().post("/")
        request.user = self.staff
        item.status = CustomerDataRightsRequest.Status.NEEDS_INFORMATION
        item.staff_note = "Internal-only review note with sensitive context."
        form = Mock(changed_data=["status", "staff_note"])
        model_admin = CustomerDataRightsRequestAdmin(CustomerDataRightsRequest, admin.site)
        model_admin.save_model(request, item, form, change=True)
        notification = Notification.objects.get(user=self.customer)
        self.assertIn("needs more information", notification.message.lower())
        self.assertNotIn("Internal-only", notification.message)
        self.assertNotIn("Sensitive private description", notification.message)

    def test_staff_queue_is_staff_only_and_shows_metrics(self):
        self.client.force_login(self.customer)
        response = self.client.get(reverse("customer_privacy_request_queue"))
        self.assertEqual(response.status_code, 403)
        self.client.force_login(self.staff)
        response = self.client.get(reverse("customer_privacy_request_queue"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("metrics", response.context)
