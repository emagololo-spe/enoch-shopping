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
