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


class StaffCustomerCareDashboardTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.customer = User.objects.create_user(
            username="care-customer", email="care-customer@example.test",
            password="Strong-test-password-123",
        )
        self.agent = User.objects.create_user(
            username="care-agent", email="care-agent@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.other_agent = User.objects.create_user(
            username="care-other-agent", email="care-other@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.ticket = SupportTicket.objects.create(
            requester=self.customer, subject="Customer order issue",
        )
        from users.models import CustomerDataRightsRequest
        self.privacy = CustomerDataRightsRequest.objects.create(
            requester=self.customer,
            request_type=CustomerDataRightsRequest.RequestType.ACCESS,
            description="Highly private customer description",
        )

    def test_dashboard_is_staff_only_and_customer_cannot_see_queue(self):
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(reverse("support:staff_customer_care")).status_code, 403)
        self.assertEqual(self.client.post(reverse("support:staff_assign_ticket_to_me", args=[self.ticket.pk])).status_code, 403)

    def test_staff_dashboard_shows_metrics_without_private_descriptions(self):
        self.client.force_login(self.agent)
        response = self.client.get(reverse("support:staff_customer_care"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["metrics"]["open_tickets"], 1)
        self.assertEqual(response.context["metrics"]["unassigned_tickets"], 1)
        self.assertEqual(response.context["metrics"]["active_privacy"], 1)
        self.assertEqual(response.context["metrics"]["unassigned_privacy"], 1)
        self.assertContains(response, "Customer order issue")
        self.assertNotContains(response, "Highly private customer description")
        self.assertContains(response, "Privacy admin review")

    def test_filters_cover_type_assignment_status_and_age(self):
        self.client.force_login(self.agent)
        response = self.client.get(reverse("support:staff_customer_care"), {
            "kind": "ticket", "assignment": "unassigned", "status": "open", "age": "recent",
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item.pk for item in response.context["queue"]], [self.ticket.pk])
        response = self.client.get(reverse("support:staff_customer_care"), {"kind": "privacy"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item.pk for item in response.context["queue"]], [self.privacy.pk])

    def test_staff_can_assign_ticket_to_self_with_audit_log(self):
        from django.contrib.admin.models import LogEntry
        self.client.force_login(self.agent)
        response = self.client.post(reverse("support:staff_assign_ticket_to_me", args=[self.ticket.pk]))
        self.assertRedirects(response, reverse("support:staff_customer_care"))
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.assigned_to, self.agent)
        self.assertTrue(LogEntry.objects.filter(object_id=str(self.ticket.pk), user=self.agent).exists())


    def test_staff_can_assign_privacy_request_to_self_with_append_only_history(self):
        from users.models import CustomerDataRightsEvent
        from django.contrib.admin.models import LogEntry
        self.client.force_login(self.agent)
        response = self.client.post(reverse("support:staff_assign_privacy_request_to_me", args=[self.privacy.pk]))
        self.assertRedirects(response, reverse("support:staff_customer_care"))
        self.privacy.refresh_from_db()
        self.assertEqual(self.privacy.assigned_to, self.agent)
        event = CustomerDataRightsEvent.objects.get(request=self.privacy)
        self.assertEqual(event.actor, self.agent)
        self.assertEqual(event.previous_status, event.new_status)
        self.assertIn("Assignment changed", event.note)
        self.assertTrue(LogEntry.objects.filter(object_id=str(self.privacy.pk), user=self.agent).exists())

    def test_customer_cannot_assign_privacy_request(self):
        self.client.force_login(self.customer)
        response = self.client.post(reverse("support:staff_assign_privacy_request_to_me", args=[self.privacy.pk]))
        self.assertEqual(response.status_code, 403)
        self.privacy.refresh_from_db()
        self.assertIsNone(self.privacy.assigned_to)
