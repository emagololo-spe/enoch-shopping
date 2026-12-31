from django.contrib.auth import get_user_model
from django.test import TestCase
from django.contrib.auth.models import Group
from django.urls import reverse
from .models import SupportTicket, TicketReply


def grant_customer_care_access(user, role):
    group, _ = Group.objects.get_or_create(name=f"ETG:DIVISION:customer-care:{role}")
    user.groups.add(group)


class SupportTicketWorkflowTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.customer = User.objects.create_user(username="support-customer", email="support-customer@example.test", password="Strong-test-password-123")
        self.other = User.objects.create_user(username="support-other", email="support-other@example.test", password="Strong-test-password-123")
        self.staff = User.objects.create_user(username="support-agent", email="support-agent@example.test", password="Strong-test-password-123", is_staff=True)
        grant_customer_care_access(self.staff, "staff")
        self.ticket = SupportTicket.objects.create(requester=self.customer, subject="Order has not arrived", category=SupportTicket.Category.ORDERS)
        from orders.models import Order
        self.own_order = Order.objects.create(user=self.customer, shipping_country="Uganda")
        self.other_order = Order.objects.create(user=self.other, shipping_country="Uganda")

    def test_customer_sees_only_own_tickets_and_cannot_open_another_ticket(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse("support:ticket_list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("support:ticket_detail", args=[self.ticket.pk])).status_code, 404)

    def test_customer_can_link_only_their_own_order_to_a_complaint(self):
        self.client.force_login(self.customer)
        response = self.client.post(reverse("support:ticket_create"), {
            "subject": "My delivery complaint", "category": "orders",
            "related_order": self.own_order.pk,
            "description": "My delivery has not arrived as expected.",
        })
        self.assertEqual(response.status_code, 302)
        ticket = SupportTicket.objects.get(subject="My delivery complaint")
        self.assertEqual(ticket.related_order_id, self.own_order.pk)

    def test_customer_cannot_link_another_customers_order(self):
        self.client.force_login(self.customer)
        response = self.client.post(reverse("support:ticket_create"), {
            "subject": "Forged order complaint", "category": "orders",
            "related_order": self.other_order.pk,
            "description": "This order belongs to someone else.",
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(SupportTicket.objects.filter(subject="Forged order complaint").exists())

    def test_customer_must_provide_a_meaningful_initial_description(self):
        self.client.force_login(self.customer)
        for description in ("", "too short"):
            with self.subTest(description=description):
                response = self.client.post(reverse("support:ticket_create"), {
                    "subject": "Incomplete complaint", "category": "technical",
                    "description": description,
                })
                self.assertEqual(response.status_code, 200)
        self.assertFalse(SupportTicket.objects.filter(subject="Incomplete complaint").exists())

    def test_support_ticket_form_rejects_control_characters_in_subject_and_description(self):
        from .forms import SupportTicketForm
        for payload in (
            {"subject": "Login" + chr(0) + " problem", "category": "account", "description": "I cannot sign in to my account."},
            {"subject": "Login problem", "category": "account", "description": "I cannot sign in" + chr(127) + " to my account."},
        ):
            with self.subTest(payload=payload):
                form = SupportTicketForm(data=payload, user=self.customer)
                self.assertFalse(form.is_valid())

    def test_support_reply_form_rejects_control_characters(self):
        from .forms import TicketReplyForm
        form = TicketReplyForm(data={"body": "Please check my order" + chr(0) + " today."})
        self.assertFalse(form.is_valid())

    def test_customer_can_create_ticket_and_reply(self):
        self.client.force_login(self.customer)
        response = self.client.post(reverse("support:ticket_create"), {"subject": "Login problem", "category": "account", "description": "I cannot sign in to my customer account."})
        self.assertEqual(response.status_code, 302)
        created = SupportTicket.objects.get(subject="Login problem")
        first_message = TicketReply.objects.get(ticket=created)
        self.assertEqual(first_message.author, self.customer)
        self.assertEqual(first_message.body, "I cannot sign in to my customer account.")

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
        self.assertEqual(response.status_code, 403)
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
        grant_customer_care_access(self.agent, "staff")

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

    def test_customer_hub_shows_only_own_refund_and_dispute_cases(self):
        from catalog.models import Category, Product
        from orders.models import Order, OrderItem, RefundRequest, RefundDispute

        category = Category.objects.create(name="Care Centre Test", slug="care-centre-test")
        product = Product.objects.create(
            name="Care Centre Item", slug="care-centre-item", category=category,
            sku="CARE-CENTRE-001", price="25000.00", currency="UGX",
            stock_quantity=3, status=Product.Status.ACTIVE,
        )
        own_order = Order.objects.create(user=self.customer, shipping_country="Uganda")
        own_item = OrderItem.objects.create(
            order=own_order, product=product, product_name=product.name,
            unit_price="25000.00", quantity=1,
        )
        own_refund = RefundRequest.objects.create(
            order_item=own_item, customer=self.customer,
            requested_amount="10000.00", reason="Item arrived damaged",
        )
        own_dispute = RefundDispute.objects.create(
            refund_request=own_refund, customer=self.customer,
            reason="I disagree with the refund decision.",
        )
        other_order = Order.objects.create(user=self.agent, shipping_country="Uganda")
        other_item = OrderItem.objects.create(
            order=other_order, product=product, product_name=product.name,
            unit_price="25000.00", quantity=1,
        )
        other_refund = RefundRequest.objects.create(
            order_item=other_item, customer=self.agent,
            requested_amount="5000.00", reason="Private other customer case",
        )
        self.client.force_login(self.customer)
        response = self.client.get(reverse("support:communication_centre"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["refund_count"], 1)
        self.assertEqual(response.context["dispute_count"], 1)
        self.assertContains(response, f"Refund #{own_refund.pk}")
        self.assertContains(response, f"Refund dispute #{own_dispute.pk}")
        self.assertNotContains(response, f"Refund #{other_refund.pk}")
        self.assertNotContains(response, "Private other customer case")

    def test_customer_hub_shows_only_own_shipments_and_returns(self):
        from orders.models import Order
        from shipping.models import Shipment, ShipmentEvent, ReturnRequest

        own_order = Order.objects.create(user=self.customer, shipping_country="Uganda")
        own_shipment = Shipment.objects.create(
            order=own_order, carrier="ETG Delivery", status=Shipment.Status.IN_TRANSIT,
        )
        ShipmentEvent.objects.create(
            shipment=own_shipment,
            event_type=ShipmentEvent.EventType.DEPARTURE,
            title="Internal-only free text title",
            description="Private courier note must not be displayed.",
            location="Private warehouse address",
        )
        own_return = ReturnRequest.objects.create(
            order=own_order, user=self.customer,
            reason="The item arrived damaged and cannot be used.",
            status=ReturnRequest.Status.REQUESTED,
        )
        other_order = Order.objects.create(user=self.agent, shipping_country="Uganda")
        other_shipment = Shipment.objects.create(
            order=other_order, carrier="Private Courier", status=Shipment.Status.OUT_FOR_DELIVERY,
        )
        other_return = ReturnRequest.objects.create(
            order=other_order, user=self.agent,
            reason="Private return reason belonging to another customer.",
        )

        self.client.force_login(self.customer)
        response = self.client.get(reverse("support:communication_centre"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["shipment_count"], 1)
        self.assertEqual(response.context["return_count"], 1)
        self.assertContains(response, own_shipment.tracking_number)
        self.assertContains(response, "Latest event: Departed")
        self.assertNotContains(response, "Internal-only free text title")
        self.assertNotContains(response, "Private courier note must not be displayed.")
        self.assertNotContains(response, "Private warehouse address")
        self.assertContains(response, f"Return #{own_return.pk}")
        self.assertNotContains(response, other_shipment.tracking_number)
        self.assertNotContains(response, f"Return #{other_return.pk}")
        self.assertNotContains(response, "Private return reason belonging to another customer")

    def test_ticket_creation_notifies_only_requester(self):
        from notifications.models import Notification
        self.client.force_login(self.customer)
        response = self.client.post(reverse("support:ticket_create"), {
            "subject": "Notification test", "category": "account",
            "description": "I need help accessing my customer account.",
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
        grant_customer_care_access(self.agent, "staff")
        self.other_agent = User.objects.create_user(
            username="care-other-agent", email="care-other@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        grant_customer_care_access(self.other_agent, "staff")
        self.ordinary_staff = User.objects.create_user(
            username="ordinary-etg-staff", email="ordinary-etg-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.care_supervisor = User.objects.create_user(
            username="care-supervisor", email="care-supervisor@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        grant_customer_care_access(self.care_supervisor, "supervisor")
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

    def test_customer_care_viewer_can_read_but_cannot_reply(self):
        viewer = get_user_model().objects.create_user(
            username="care-viewer", email="care-viewer@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        grant_customer_care_access(viewer, "viewer")
        self.client.force_login(viewer)
        self.assertEqual(self.client.get(reverse("support:ticket_detail", args=[self.ticket.pk])).status_code, 200)
        response = self.client.post(
            reverse("support:ticket_detail", args=[self.ticket.pk]),
            {"body": "Unauthorized viewer response"},
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(self.ticket.replies.filter(body="Unauthorized viewer response").exists())

    def test_generic_etg_staff_without_customer_care_scope_cannot_open_staff_queue(self):
        self.client.force_login(self.ordinary_staff)
        self.assertEqual(self.client.get(reverse("support:staff_customer_care")).status_code, 403)
        self.assertEqual(self.client.get(reverse("support:ticket_detail", args=[self.ticket.pk])).status_code, 404)
        self.assertEqual(self.client.post(
            reverse("support:ticket_update_status", args=[self.ticket.pk]),
            {"status": "resolved"},
        ).status_code, 403)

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


    def test_staff_cannot_self_assign_ticket_already_owned_by_another_agent(self):
        other_agent = get_user_model().objects.create_user(
            username="existing-ticket-owner", email="existing-ticket-owner@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        grant_customer_care_access(other_agent, "staff")
        self.ticket.assigned_to = other_agent
        self.ticket.save(update_fields=("assigned_to",))
        self.client.force_login(self.agent)
        self.client.post(reverse("support:staff_assign_ticket_to_me", args=[self.ticket.pk]))
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.assigned_to, other_agent)

    def test_staff_cannot_self_assign_closed_ticket(self):
        self.ticket.status = SupportTicket.Status.CLOSED
        self.ticket.save(update_fields=("status",))
        self.client.force_login(self.agent)
        self.client.post(reverse("support:staff_assign_ticket_to_me", args=[self.ticket.pk]))
        self.ticket.refresh_from_db()
        self.assertIsNone(self.ticket.assigned_to_id)

    def test_status_transition_cannot_reopen_resolved_ticket_directly(self):
        self.ticket.status = SupportTicket.Status.RESOLVED
        self.ticket.save(update_fields=("status",))
        self.client.force_login(self.agent)
        self.client.post(
            reverse("support:ticket_update_status", args=[self.ticket.pk]),
            {"status": SupportTicket.Status.OPEN},
        )
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, SupportTicket.Status.RESOLVED)

    def test_closed_ticket_status_is_terminal(self):
        self.ticket.status = SupportTicket.Status.CLOSED
        self.ticket.save(update_fields=("status",))
        self.client.force_login(self.agent)
        self.client.post(
            reverse("support:ticket_update_status", args=[self.ticket.pk]),
            {"status": SupportTicket.Status.IN_PROGRESS},
        )
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, SupportTicket.Status.CLOSED)

    def test_status_update_rejects_multiple_submitted_status_values(self):
        self.client.force_login(self.agent)
        from django.http import QueryDict
        payload = QueryDict("", mutable=True)
        payload.appendlist("status", SupportTicket.Status.RESOLVED)
        payload.appendlist("status", SupportTicket.Status.CLOSED)
        response = self.client.post(
            reverse("support:ticket_update_status", args=[self.ticket.pk]),
            payload.urlencode(),
            content_type="application/x-www-form-urlencoded",
        )
        self.assertEqual(response.status_code, 400)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, SupportTicket.Status.OPEN)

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

    def test_performance_report_calculates_first_response_resolution_and_privacy_completion(self):
        from datetime import timedelta
        from django.utils import timezone
        from users.models import CustomerDataRightsEvent, CustomerDataRightsRequest
        now = timezone.now()
        ticket = SupportTicket.objects.create(requester=self.customer, subject="Measured ticket")
        SupportTicket.objects.filter(pk=ticket.pk).update(created_at=now - timedelta(hours=10))
        customer_reply = TicketReply.objects.create(
            ticket=ticket, author=self.customer, body="Customer follow-up",
        )
        TicketReply.objects.filter(pk=customer_reply.pk).update(created_at=now - timedelta(hours=9))
        staff_reply = TicketReply.objects.create(
            ticket=ticket, author=self.agent, body="Private staff response",
        )
        TicketReply.objects.filter(pk=staff_reply.pk).update(created_at=now - timedelta(hours=8))
        ticket.status = SupportTicket.Status.RESOLVED
        ticket.resolved_at = now - timedelta(hours=2)
        ticket.save(update_fields=("status", "resolved_at"))
        privacy = CustomerDataRightsRequest.objects.create(
            requester=self.customer,
            request_type=CustomerDataRightsRequest.RequestType.ACCESS,
            description="Secret privacy description",
        )
        CustomerDataRightsRequest.objects.filter(pk=privacy.pk).update(received_at=now - timedelta(hours=6))
        privacy.status = CustomerDataRightsRequest.Status.COMPLETED
        privacy.closed_at = now - timedelta(hours=1)
        privacy.save(update_fields=("status", "closed_at"))
        CustomerDataRightsEvent.objects.create(
            request=privacy, actor=self.agent,
            previous_status="reviewing", new_status="completed",
            note="Sensitive internal note must not appear",
        )
        self.client.force_login(self.agent)
        response = self.client.get(reverse("support:staff_customer_care"), {"period": "30"})
        self.assertEqual(response.status_code, 200)
        report = response.context["performance"]
        self.assertEqual(report["tickets_created"], 2)
        self.assertEqual(report["tickets_with_staff_response"], 1)
        self.assertEqual(report["first_response_hours"], 2.0)
        self.assertEqual(report["tickets_resolved"], 1)
        self.assertEqual(report["resolution_hours"], 8.0)
        self.assertEqual(report["privacy_received"], 2)
        self.assertEqual(report["privacy_completed"], 1)
        self.assertEqual(report["privacy_completion_hours"], 5.0)
        self.assertContains(response, "care-agent")
        self.assertNotContains(response, "Private staff response")
        self.assertNotContains(response, "Secret privacy description")
        self.assertNotContains(response, "Sensitive internal note must not appear")

    def test_performance_period_is_limited_to_supported_windows(self):
        self.client.force_login(self.agent)
        response = self.client.get(reverse("support:staff_customer_care"), {"period": "365"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["performance"]["period_days"], 30)


    def test_ticket_response_target_and_overdue_metric(self):
        from datetime import timedelta
        from django.test import override_settings
        from django.utils import timezone
        SupportTicket.objects.filter(pk=self.ticket.pk).update(created_at=timezone.now() - timedelta(hours=3))
        self.client.force_login(self.agent)
        with override_settings(ETG_SUPPORT_SLA_HOURS={"normal": 2}):
            response = self.client.get(reverse("support:staff_customer_care"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["metrics"]["overdue_sla_tickets"], 1)
        self.assertContains(response, "Overdue")

    def test_staff_response_stops_first_response_sla_clock(self):
        from datetime import timedelta
        from django.utils import timezone
        from .sla import ticket_response_sla

        self.ticket.created_at = timezone.now() - timedelta(days=5)
        self.ticket.save(update_fields=("created_at",))
        self.assertTrue(ticket_response_sla(self.ticket)["overdue"])
        TicketReply.objects.create(
            ticket=self.ticket, author=self.agent,
            body="We are reviewing your request.",
        )
        result = ticket_response_sla(self.ticket)
        self.assertTrue(result["responded"])
        self.assertFalse(result["overdue"])
        self.assertIsNotNone(result["first_response_at"])

    def test_staff_can_escalate_only_overdue_active_ticket_with_audit_history(self):
        from datetime import timedelta
        from django.contrib.admin.models import LogEntry
        from django.test import override_settings
        from django.utils import timezone
        SupportTicket.objects.filter(pk=self.ticket.pk).update(created_at=timezone.now() - timedelta(hours=3))
        self.client.force_login(self.agent)
        with override_settings(ETG_SUPPORT_SLA_HOURS={"normal": 2}):
            response = self.client.post(reverse("support:staff_escalate_ticket", args=[self.ticket.pk]))
        self.assertRedirects(response, reverse("support:staff_customer_care"))
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.priority, SupportTicket.Priority.URGENT)
        self.assertTrue(LogEntry.objects.filter(object_id=str(self.ticket.pk), user=self.agent, change_message__contains="Escalated overdue support ticket").exists())

    def test_customer_cannot_escalate_ticket_and_non_overdue_ticket_is_unchanged(self):
        from django.test import override_settings
        self.client.force_login(self.customer)
        self.assertEqual(self.client.post(reverse("support:staff_escalate_ticket", args=[self.ticket.pk])).status_code, 403)
        self.client.force_login(self.agent)
        with override_settings(ETG_SUPPORT_SLA_HOURS={"normal": 48}):
            self.client.post(reverse("support:staff_escalate_ticket", args=[self.ticket.pk]))
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.priority, SupportTicket.Priority.NORMAL)


    def test_overdue_privacy_escalation_assigns_supervisor_audits_and_notifies(self):
        from datetime import timedelta
        from django.contrib.admin.models import LogEntry
        from django.test import override_settings
        from django.utils import timezone
        from notifications.models import Notification
        from users.models import CustomerDataRightsEvent, CustomerDataRightsRequest
        privacy = CustomerDataRightsRequest.objects.create(
            requester=self.customer, request_type=CustomerDataRightsRequest.RequestType.ACCESS,
            description="Confidential request details",
        )
        CustomerDataRightsRequest.objects.filter(pk=privacy.pk).update(received_at=timezone.now() - timedelta(days=9))
        self.client.force_login(self.care_supervisor)
        with override_settings(ETG_PRIVACY_REVIEW_TARGET_DAYS=7):
            response = self.client.post(
                reverse("support:staff_escalate_privacy_request", args=[privacy.pk]),
                {"supervisor_id": self.care_supervisor.pk},
            )
        self.assertRedirects(response, reverse("support:staff_customer_care"))
        privacy.refresh_from_db()
        self.assertEqual(privacy.assigned_to, self.care_supervisor)
        event = CustomerDataRightsEvent.objects.get(request=privacy)
        self.assertIn("Overdue case escalated", event.note)
        self.assertTrue(LogEntry.objects.filter(object_id=str(privacy.pk), user=self.care_supervisor, change_message__contains="Escalated overdue privacy request").exists())
        notice = Notification.objects.get(user=self.care_supervisor, related_type="privacy_request", related_id=privacy.pk)
        self.assertNotIn("Confidential request details", notice.message)

    def test_customer_cannot_escalate_privacy_request(self):
        from users.models import CustomerDataRightsRequest
        privacy = CustomerDataRightsRequest.objects.create(
            requester=self.customer, request_type=CustomerDataRightsRequest.RequestType.ACCESS,
            description="Private",
        )
        self.client.force_login(self.customer)
        response = self.client.post(
            reverse("support:staff_escalate_privacy_request", args=[privacy.pk]),
            {"supervisor_id": self.agent.pk},
        )
        self.assertEqual(response.status_code, 403)

    def test_privacy_escalation_rejects_non_overdue_request(self):
        from django.test import override_settings
        from users.models import CustomerDataRightsRequest
        privacy = CustomerDataRightsRequest.objects.create(
            requester=self.customer, request_type=CustomerDataRightsRequest.RequestType.ACCESS,
            description="Private",
        )
        self.client.force_login(self.agent)
        with override_settings(ETG_PRIVACY_REVIEW_TARGET_DAYS=30):
            self.client.post(
                reverse("support:staff_escalate_privacy_request", args=[privacy.pk]),
                {"supervisor_id": self.agent.pk},
            )
        privacy.refresh_from_db()
        self.assertIsNone(privacy.assigned_to_id)

    def test_performance_report_is_staff_only(self):
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(reverse("support:staff_customer_care"), {"period": "7"}).status_code, 403)



class StaffSupervisorControlCentreTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.customer = User.objects.create_user(
            username="supervisor-customer", email="supervisor-customer@example.test",
            password="Strong-test-password-123",
        )
        self.supervisor = User.objects.create_user(
            username="supervisor-one", email="supervisor-one@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        grant_customer_care_access(self.supervisor, "supervisor")
        self.agent = User.objects.create_user(
            username="supervisor-agent", email="supervisor-agent@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        grant_customer_care_access(self.agent, "staff")
        self.unscoped_staff = User.objects.create_user(
            username="unscoped-support-staff", email="unscoped-support-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.ticket = SupportTicket.objects.create(
            requester=self.customer, subject="Public queue subject",
        )
        from users.models import CustomerDataRightsRequest
        self.privacy = CustomerDataRightsRequest.objects.create(
            requester=self.customer,
            request_type=CustomerDataRightsRequest.RequestType.ACCESS,
            description="Highly confidential privacy description",
        )

    def test_supervisor_centre_is_staff_only(self):
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(reverse("support:staff_supervisor_control_centre")).status_code, 403)
        self.assertEqual(self.client.post(
            reverse("support:staff_supervisor_reassign_ticket", args=[self.ticket.pk]),
            {"assignee_id": self.agent.pk},
        ).status_code, 403)

    def test_customer_care_staff_cannot_access_supervisor_controls(self):
        self.client.force_login(self.agent)
        self.assertEqual(self.client.get(reverse("support:staff_supervisor_control_centre")).status_code, 403)
        self.assertEqual(self.client.post(
            reverse("support:staff_supervisor_reassign_ticket", args=[self.ticket.pk]),
            {"assignee_id": self.agent.pk},
        ).status_code, 403)

    def test_supervisor_centre_shows_workload_and_hides_private_descriptions(self):
        self.ticket.assigned_to = self.agent
        self.ticket.save(update_fields=("assigned_to",))
        self.client.force_login(self.supervisor)
        response = self.client.get(reverse("support:staff_supervisor_control_centre"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["metrics"]["active_tickets"], 1)
        self.assertEqual(response.context["metrics"]["active_privacy"], 1)
        self.assertContains(response, "Public queue subject")
        self.assertNotContains(response, "Highly confidential privacy description")
        self.assertContains(response, "division-level attribution is not yet available")

    def test_supervisor_workload_and_assignee_choices_exclude_unscoped_staff(self):
        self.client.force_login(self.supervisor)
        response = self.client.get(reverse("support:staff_supervisor_control_centre"))
        self.assertEqual(response.status_code, 200)
        workload_ids = {row["staff"].pk for row in response.context["workload"]}
        assignee_ids = {row.pk for row in response.context["staff_supervisors"]}
        self.assertNotIn(self.unscoped_staff.pk, workload_ids)
        self.assertNotIn(self.unscoped_staff.pk, assignee_ids)
        self.assertIn(self.agent.pk, workload_ids)
        self.assertIn(self.supervisor.pk, assignee_ids)

    def test_supervisor_can_reassign_ticket_with_audit_and_safe_notification(self):
        from django.contrib.admin.models import LogEntry
        from notifications.models import Notification
        self.client.force_login(self.supervisor)
        response = self.client.post(
            reverse("support:staff_supervisor_reassign_ticket", args=[self.ticket.pk]),
            {"assignee_id": self.agent.pk},
        )
        self.assertRedirects(response, reverse("support:staff_supervisor_control_centre"))
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.assigned_to, self.agent)
        self.assertTrue(LogEntry.objects.filter(
            object_id=str(self.ticket.pk), user=self.supervisor,
            change_message__contains="Supervisor reassigned support ticket",
        ).exists())
        notice = Notification.objects.get(user=self.agent, related_type="support_ticket", related_id=self.ticket.pk)
        self.assertNotIn(self.ticket.subject, notice.message)

    def test_supervisor_cannot_assign_privacy_to_staff_outside_customer_care(self):
        from django.contrib.auth import get_user_model
        ordinary = get_user_model().objects.create_user(
            username="unscoped-privacy-assignee",
            email="unscoped-privacy-assignee@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.client.force_login(self.supervisor)
        response = self.client.post(
            reverse("support:staff_supervisor_reassign_privacy", args=[self.privacy.pk]),
            {"assignee_id": ordinary.pk},
        )
        self.assertEqual(response.status_code, 404)
        self.privacy.refresh_from_db()
        self.assertIsNone(self.privacy.assigned_to_id)

    def test_supervisor_can_reassign_privacy_with_append_only_audit_and_notification(self):
        from django.contrib.admin.models import LogEntry
        from notifications.models import Notification
        from users.models import CustomerDataRightsEvent
        self.client.force_login(self.supervisor)
        response = self.client.post(
            reverse("support:staff_supervisor_reassign_privacy", args=[self.privacy.pk]),
            {"assignee_id": self.agent.pk},
        )
        self.assertRedirects(response, reverse("support:staff_supervisor_control_centre"))
        self.privacy.refresh_from_db()
        self.assertEqual(self.privacy.assigned_to, self.agent)
        event = CustomerDataRightsEvent.objects.get(request=self.privacy)
        self.assertEqual(event.actor, self.supervisor)
        self.assertIn("Supervisor reassignment", event.note)
        self.assertTrue(LogEntry.objects.filter(
            object_id=str(self.privacy.pk), user=self.supervisor,
            change_message__contains="Supervisor reassigned privacy request",
        ).exists())
        notice = Notification.objects.get(user=self.agent, related_type="privacy_request", related_id=self.privacy.pk)
        self.assertNotIn("Highly confidential privacy description", notice.message)

    def test_supervisor_cannot_assign_case_to_staff_outside_customer_care(self):
        from django.contrib.auth import get_user_model
        ordinary = get_user_model().objects.create_user(
            username="unscoped-assignee", email="unscoped-assignee@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.client.force_login(self.supervisor)
        response = self.client.post(
            reverse("support:staff_supervisor_reassign_ticket", args=[self.ticket.pk]),
            {"assignee_id": ordinary.pk},
        )
        self.assertEqual(response.status_code, 404)
        self.ticket.refresh_from_db()
        self.assertIsNone(self.ticket.assigned_to_id)

    def test_reassignment_rejects_nonstaff_assignee_and_closed_cases(self):
        from django.contrib.auth import get_user_model
        self.client.force_login(self.supervisor)
        response = self.client.post(
            reverse("support:staff_supervisor_reassign_ticket", args=[self.ticket.pk]),
            {"assignee_id": self.customer.pk},
        )
        self.assertEqual(response.status_code, 404)
        self.ticket.status = SupportTicket.Status.CLOSED
        self.ticket.save(update_fields=("status",))
        self.client.post(
            reverse("support:staff_supervisor_reassign_ticket", args=[self.ticket.pk]),
            {"assignee_id": self.agent.pk},
        )
        self.ticket.refresh_from_db()
        self.assertIsNone(self.ticket.assigned_to_id)
        inactive = get_user_model().objects.create_user(
            username="inactive-supervisor", email="inactive-supervisor@example.test",
            password="Strong-test-password-123", is_staff=True, is_active=False,
        )
        response = self.client.post(
            reverse("support:staff_supervisor_reassign_privacy", args=[self.privacy.pk]),
            {"assignee_id": inactive.pk},
        )
        self.assertEqual(response.status_code, 404)
        self.privacy.refresh_from_db()
        self.assertIsNone(self.privacy.assigned_to_id)
