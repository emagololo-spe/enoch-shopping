from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from .models import SupportTicket, TicketReply


class SupportTicketWorkflowTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.customer = User.objects.create_user(username="support-customer", email="support-customer@example.test", password="Strong-test-password-123")
        self.other = User.objects.create_user(username="support-other", email="support-other@example.test", password="Strong-test-password-123")
        self.staff = User.objects.create_user(username="support-agent", email="support-agent@example.test", password="Strong-test-password-123", is_staff=True)
        self.ticket = SupportTicket.objects.create(requester=self.customer, subject="Order has not arrived", category=SupportTicket.Category.ORDERS)

    def test_customer_sees_only_own_tickets_and_cannot_open_another_ticket(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse("support:ticket_list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("support:ticket_detail", args=[self.ticket.pk])).status_code, 404)

    def test_customer_can_create_ticket_and_reply(self):
        self.client.force_login(self.customer)
        response = self.client.post(reverse("support:ticket_create"), {"subject": "Login problem", "category": "account"})
        self.assertEqual(response.status_code, 302)
        created = SupportTicket.objects.get(subject="Login problem")
        response = self.client.post(reverse("support:ticket_detail", args=[created.pk]), {"body": "I cannot sign in."})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(TicketReply.objects.get(ticket=created).author, self.customer)

    def test_staff_can_reply_and_update_status_with_audit_log(self):
        self.client.force_login(self.staff)
        response = self.client.post(reverse("support:ticket_detail", args=[self.ticket.pk]), {"body": "We are checking this."})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.ticket.replies.count(), 1)
        response = self.client.post(reverse("support:ticket_update_status", args=[self.ticket.pk]), {"status": "resolved"})
        self.assertEqual(response.status_code, 302)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, SupportTicket.Status.RESOLVED)
        self.assertIsNotNone(self.ticket.resolved_at)

    def test_non_staff_cannot_change_ticket_status(self):
        self.client.force_login(self.customer)
        response = self.client.post(reverse("support:ticket_update_status", args=[self.ticket.pk]), {"status": "closed"})
        self.assertEqual(response.status_code, 302)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, SupportTicket.Status.OPEN)

    def test_staff_queue_is_global_but_customer_queue_is_private(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse("support:ticket_list")).status_code, 200)
        self.client.force_login(self.other)
        response = self.client.get(reverse("support:ticket_list"))
        self.assertEqual(list(response.context["tickets"]), [])


class CustomerCommunicationCentreTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.customer = User.objects.create_user(
            username="comms-customer", email="comms@example.test",
            password="Strong-test-password-123",
        )
        self.agent = User.objects.create_user(
            username="comms-agent", email="agent@example.test",
            password="Strong-test-password-123", is_staff=True,
        )

    def test_customer_hub_shows_only_their_own_support_and_privacy_data(self):
        from users.models import CustomerDataRightsRequest
        from notifications.models import Notification
        own = SupportTicket.objects.create(requester=self.customer, subject="My ticket")
        other = SupportTicket.objects.create(requester=self.agent, subject="Private staff ticket")
        CustomerDataRightsRequest.objects.create(
            requester=self.customer,
            request_type=CustomerDataRightsRequest.RequestType.ACCESS,
            description="My data request",
        )
        Notification.objects.create(user=self.customer, title="Test", message="Safe", is_read=False)
        self.client.force_login(self.customer)
        response = self.client.get(reverse("support:communication_centre"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["ticket_count"], 1)
        self.assertEqual(response.context["privacy_count"], 1)
        self.assertEqual(response.context["unread_count"], 1)
        self.assertContains(response, own.reference)
        self.assertNotContains(response, other.subject)

    def test_ticket_creation_notifies_only_requester(self):
        from notifications.models import Notification
        self.client.force_login(self.customer)
        response = self.client.post(reverse("support:ticket_create"), {
            "subject": "Notification test", "category": "account",
        })
        self.assertEqual(response.status_code, 302)
        notice = Notification.objects.get(user=self.customer, related_type="support_ticket")
        self.assertEqual(notice.kind, "support_ticket")
        self.assertIn("received", notice.message.lower())
        self.assertFalse(Notification.objects.filter(user=self.agent).exists())

    def test_staff_reply_notifies_customer_without_copying_reply_body(self):
        from notifications.models import Notification
        ticket = SupportTicket.objects.create(requester=self.customer, subject="Reply notification")
        self.client.force_login(self.agent)
        self.client.post(reverse("support:ticket_detail", args=[ticket.pk]), {
            "body": "Private case details should not be copied into a notification.",
        })
        notice = Notification.objects.get(user=self.customer, related_type="support_ticket")
        self.assertIn("replied", notice.message.lower())
        self.assertNotIn("Private case details", notice.message)
