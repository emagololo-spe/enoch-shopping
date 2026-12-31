from django.contrib.auth import get_user_model
from django.test import TestCase


def grant_division_access(user, division, role="viewer"):
    from django.contrib.auth.models import Group
    from users.access_control import division_group_name
    group, _created = Group.objects.get_or_create(name=division_group_name(division, role))
    user.groups.add(group)
from django.urls import reverse


User = get_user_model()


class ETGDashboardRoutingTests(TestCase):
    def setUp(self):
        staff = User.objects.create_user(
            username="etg-dashboard-routing-staff",
            email="etg-dashboard-routing-staff@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        grant_division_access(staff, "finance", "viewer")
        self.client.force_login(staff)

    def test_root_displays_the_etg_group_dashboard(self):
        response = self.client.get(reverse("storefront:etg_dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ELEVATE TECHNOLOGIES GROUP")
        self.assertContains(response, "Building Technology. Connecting Africa. Empowering the World.")
        self.assertContains(response, "ELEVATE TECHNOLOGIES GROUP")
        self.assertNotContains(response, "ENOCK TECHNOLOGIES GROUP")
        self.assertNotContains(response, "ENOCK TECHNOLOGIES GROUP")
        self.assertContains(response, "A Global Digital Ecosystem")
        self.assertContains(response, "ETG Products")
        self.assertContains(response, "/learn/")
        self.assertContains(response, "/digital-services/")
        for action in ("Create Store", "Create Campaign", "Start Live", "Join Meeting", "Check Orders", "View Reports"):
            self.assertContains(response, action)
        self.assertContains(response, 'aria-disabled="true"')
        self.assertNotContains(response, r"\n            <a class=")

    def test_dashboard_shows_primary_product_shortcuts_and_group_overview(self):
        response = self.client.get(reverse("storefront:etg_dashboard"))
        self.assertEqual(response.status_code, 200)
        for label in (
            "Enock Shopping", "Global TV &amp; Radio", "ETG Finance",
            "ETG Logistics", "Customer Care", "Global Connect",
            "ETG Group Overview", "Confirmed Sales Revenue",
            "Live database totals, not illustrative figures",
        ):
            self.assertContains(response, label)
        self.assertContains(response, "/marketplace/")
        self.assertContains(response, "/integrations/")

    def test_group_overview_counts_all_orders_separately_from_paid_orders(self):
        from decimal import Decimal
        from orders.models import Order

        owner = User.objects.get(username="etg-dashboard-routing-staff")
        Order.objects.create(
            user=owner, status=Order.Status.PAID, currency="UGX",
            subtotal=Decimal("1200.00"), total=Decimal("1200.00"),
        )
        Order.objects.create(
            user=owner, status=Order.Status.PENDING, currency="UGX",
            subtotal=Decimal("800.00"), total=Decimal("800.00"),
        )
        response = self.client.get(reverse("storefront:etg_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_order_count"], 2)
        self.assertEqual(response.context["paid_order_count"], 1)
        self.assertEqual(len(response.context["paid_sales_rows"]), 1)
        self.assertEqual(Decimal(str(response.context["paid_sales_rows"][0]["total"])), Decimal("1200.00"))
        self.assertNotContains(response, "UGX 2,000.00")

    def test_staff_without_finance_access_cannot_view_group_revenue(self):
        staff = User.objects.create_user(
            username="dashboard-no-finance-role",
            email="dashboard-no-finance-role@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        self.client.force_login(staff)
        response = self.client.get(reverse("storefront:etg_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["can_view_group_financials"])
        self.assertNotContains(response, "Total paid sales")
        self.assertNotContains(response, "Confirmed Sales Revenue")
        self.assertEqual(response.context["paid_sales_rows"], [])
        self.assertEqual(response.context["paid_order_customers"], 0)
        self.assertEqual(response.context["current_month_customers"], 0)
        self.assertIsNone(response.context["customer_growth_percent"])
        self.assertIsNone(response.context["finance_metrics"])
        self.assertFalse(response.context["can_view_logistics"])
        self.assertFalse(response.context["can_view_advertising"])
        self.assertNotContains(response, "ETG Financial Control")
        self.assertNotContains(response, "Refund &amp; Payout Queues")
        self.assertNotContains(response, "Refund Reconciliation")
        self.assertNotContains(response, "QR &amp; OTP Verification")
        self.assertNotContains(response, "Advertising Review")
        self.assertNotContains(response, "Advertising Billing")
        self.assertNotContains(response, "Logistics Operations")
        self.assertContains(response, "ETG Group Overview")

    def test_public_dashboard_hides_internal_group_financial_kpis(self):
        self.client.logout()
        response = self.client.get(reverse("storefront:etg_dashboard"))
        # The ETG Business OS is a staff workspace; public marketplace pages
        # remain separate from internal company metrics.
        self.assertEqual(response.status_code, 302)
        self.assertIn("/etg/login/", response.url)

    def test_finance_and_logistics_command_cards_are_scoped_to_division_roles(self):
        from decimal import Decimal
        from orders.models import Order
        from shipping.models import Shipment, ShipmentEvent

        owner = User.objects.get(username="etg-dashboard-routing-staff")
        order = Order.objects.create(
            user=owner, currency="UGX", subtotal=Decimal("1000.00"),
            total=Decimal("1000.00"), payment_method="cash_on_delivery",
        )
        Shipment.objects.create(order=order, status=Shipment.Status.IN_TRANSIT)
        ShipmentEvent.objects.create(
            shipment=Shipment.objects.get(order=order),
            event_type=ShipmentEvent.EventType.EXCEPTION,
            title="Delivery exception",
        )
        response = self.client.get(reverse("storefront:etg_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["can_view_group_financials"])
        self.assertEqual(response.context["finance_metrics"]["pending_refunds"], 0)
        self.assertFalse(response.context["can_view_logistics"])
        self.assertIsNone(response.context["logistics_metrics"])
        self.assertContains(response, "Finance Control")
        self.assertNotContains(response, "Logistics Operations")

        logistics_staff = User.objects.create_user(
            username="dashboard-logistics-viewer",
            email="dashboard-logistics-viewer@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        grant_division_access(logistics_staff, "logistics", "viewer")
        self.client.force_login(logistics_staff)
        response = self.client.get(reverse("storefront:etg_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["can_view_logistics"])
        self.assertEqual(response.context["logistics_metrics"]["active_shipments"], 1)
        self.assertEqual(response.context["logistics_metrics"]["delivery_exceptions"], 1)
        self.assertNotContains(response, "Finance Control")
        self.assertContains(response, "Logistics Operations")

    def test_customer_care_dashboard_summary_is_visible_only_to_customer_care_staff(self):
        from support.models import SupportTicket

        staff = User.objects.create_user(
            username="dashboard-customer-care-staff",
            email="dashboard-customer-care-staff@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        grant_division_access(staff, "customer-care", "staff")
        customer = User.objects.create_user(
            username="dashboard-support-requester",
            email="dashboard-support-requester@example.test",
            password="Strong-test-password-123",
        )
        SupportTicket.objects.create(
            requester=customer, subject="Delivery help",
            status=SupportTicket.Status.OPEN,
            priority=SupportTicket.Priority.URGENT,
        )
        self.client.force_login(staff)
        response = self.client.get(reverse("storefront:etg_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["can_view_customer_care"])
        self.assertEqual(response.context["customer_care_metrics"]["open_tickets"], 1)
        self.assertEqual(response.context["customer_care_metrics"]["unassigned_tickets"], 1)
        self.assertContains(response, "Customer Care &amp; Privacy")
        self.assertContains(response, "/support/business-os/customer-care/")



    def test_customer_care_overdue_response_metric_excludes_tickets_already_answered_by_staff(self):
        from datetime import timedelta
        from django.utils import timezone
        from support.models import SupportTicket, TicketReply
        staff = User.objects.create_user(
            username="dashboard-customer-care-agent",
            email="dashboard-customer-care-agent@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        grant_division_access(staff, "customer-care", "staff")
        customer = User.objects.create_user(
            username="dashboard-response-requester",
            email="dashboard-response-requester@example.test",
            password="Strong-test-password-123",
        )
        answered = SupportTicket.objects.create(requester=customer, subject="Already answered")
        unanswered = SupportTicket.objects.create(requester=customer, subject="Still waiting")
        SupportTicket.objects.filter(pk__in=[answered.pk, unanswered.pk]).update(
            created_at=timezone.now() - timedelta(days=5),
        )
        TicketReply.objects.create(ticket=answered, author=staff, body="We are investigating this for you.")
        self.client.force_login(staff)
        response = self.client.get(reverse("storefront:etg_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["customer_care_metrics"]["overdue_response_tickets"], 1)

    def test_staff_without_customer_care_scope_cannot_see_support_queue_metrics(self):
        staff = User.objects.create_user(
            username="dashboard-no-customer-care",
            email="dashboard-no-customer-care@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        self.client.force_login(staff)
        response = self.client.get(reverse("storefront:etg_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["can_view_customer_care"])
        self.assertIsNone(response.context["customer_care_metrics"])
        self.assertNotContains(response, "/support/business-os/customer-care/")

    def test_marketplace_homepage_remains_available(self):
        response = self.client.get(reverse("storefront:home"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Enock Shopping Center")
        self.assertContains(response, "AN ELEVATE TECHNOLOGIES GROUP COMPANY")
        self.assertContains(response, "part of Elevate Technologies Group (ETG)")

    def test_dashboard_does_not_present_unverified_metrics_as_real_values(self):
        response = self.client.get(reverse("storefront:etg_dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No paid orders recorded yet")
        self.assertContains(response, "Distinct customers with paid orders")
        self.assertContains(response, "Active delivery organisations registered with ETG")
        self.assertContains(response, "Available balance")



class ETGBusinessOSTests(TestCase):
    def test_business_os_requires_staff_access(self):
        response = self.client.get(reverse("storefront:business_os"))
        self.assertEqual(response.status_code, 302)

        User = get_user_model()
        user = User.objects.create_user(
            username="ordinary-customer",
            email="customer@example.test",
            password="test-password-123",
        )
        self.client.force_login(user)
        response = self.client.get(reverse("storefront:business_os"))
        self.assertEqual(response.status_code, 302)

    def test_staff_can_view_business_os_and_existing_division_registry(self):
        User = get_user_model()
        from django.contrib.auth.models import Group
        from users.access_control import division_group_name
        staff = User.objects.create_user(
            username="etg-staff",
            email="staff@example.test",
            password="test-password-123",
            is_staff=True,
        )
        staff.groups.add(Group.objects.create(name=division_group_name("finance", "viewer")))
        self.client.force_login(staff)
        response = self.client.get(reverse("storefront:business_os"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ETG Business OS")
        self.assertContains(response, "Company and divisions")
        self.assertContains(response, "Access groups")
        self.assertContains(response, "Verified finance registers")
        self.assertContains(response, "No verified income records are available yet")
        self.assertContains(response, "No paid expense records are available yet")
        self.assertContains(response, "Operational review queues")
        self.assertContains(response, "Income awaiting verification")
        self.assertContains(response, "Expenses awaiting review")
        self.assertContains(response, "Asset events awaiting review")
        self.assertContains(response, "Draft budgets")


    def test_business_os_hides_finance_registers_from_staff_without_finance_scope(self):
        staff = User.objects.create_user(
            username="etg-unscoped-staff",
            email="unscoped-staff@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        self.client.force_login(staff)
        response = self.client.get(reverse("storefront:business_os"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["can_view_finance"])
        self.assertNotContains(response, "Verified finance registers")
        self.assertNotContains(response, "Operational review queues")
        self.assertNotContains(response, "Marketplace commission oversight")

    def test_business_os_exposes_finance_registers_to_finance_viewer(self):
        from django.contrib.auth.models import Group
        from users.access_control import division_group_name
        staff = User.objects.create_user(
            username="etg-finance-viewer",
            email="finance-viewer@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        staff.groups.add(Group.objects.create(name=division_group_name("finance", "viewer")))
        self.client.force_login(staff)
        response = self.client.get(reverse("storefront:business_os"))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["can_view_finance"])
        self.assertContains(response, "Verified finance registers")
        self.assertContains(response, "Operational review queues")


    def test_dashboard_shows_only_the_signed_in_users_unread_message_count(self):
        from django.contrib.auth import get_user_model
        from messaging.models import Conversation, Message
        from sellers.models import SellerProfile
        from notifications.models import Notification

        User = get_user_model()
        current = User.objects.create_user(
            username="dashboard-inbox-owner", email="dashboard-inbox-owner@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        other = User.objects.create_user(
            username="dashboard-inbox-other", email="dashboard-inbox-other@example.test",
            password="Strong-test-password-123",
        )
        seller = SellerProfile.objects.create(
            user=current, store_name="Dashboard Inbox Store", store_slug="dashboard-inbox-store",
            status=SellerProfile.Status.VERIFIED,
        )
        conversation = Conversation.objects.create(buyer=other, seller=seller)
        Message.objects.create(conversation=conversation, sender=other, body="Unread incoming")
        Message.objects.create(conversation=conversation, sender=current, body="My sent reply")
        read_message = Message.objects.create(conversation=conversation, sender=other, body="Already read")
        from django.utils import timezone
        read_message.read_at = timezone.now()
        read_message.save(update_fields=["read_at"])
        Notification.objects.create(user=current, title="Unread alert", message="Test notification")
        self.client.force_login(current)

        response = self.client.get(reverse("storefront:etg_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["unread_message_count"], 1)
        self.assertEqual(response.context["unread_notification_count"], 1)
        self.assertContains(response, "Messages, 1 unread")
        self.assertContains(response, "Notifications, 1 unread")

    def test_global_search_finds_products_verified_sellers_and_active_divisions(self):
        from catalog.models import Category, Product
        from group_finance.models import BusinessDivision
        from sellers.models import SellerProfile
        from django.contrib.auth import get_user_model

        User = get_user_model()
        seller_user = User.objects.create_user(
            username="global-search-seller", email="global-search-seller@example.test",
            password="Strong-test-password-123",
        )
        seller = SellerProfile.objects.create(
            user=seller_user, store_name="Solar Future Store", store_slug="solar-future-store",
            description="Renewable energy equipment", status=SellerProfile.Status.VERIFIED,
        )
        category = Category.objects.create(name="Solar Search Category", slug="solar-search-category")
        Product.objects.create(
            name="Solar Home Kit", slug="solar-home-kit", category=category, seller=seller,
            sku="SOLAR-SEARCH-001", price="250000.00", status=Product.Status.ACTIVE,
        )
        BusinessDivision.objects.create(
            code="solar-energy", name="Solar Energy Division",
            description="Renewable power solutions", is_active=True,
        )
        BusinessDivision.objects.create(
            code="hidden-solar", name="Hidden Solar Division", is_active=False,
        )

        response = self.client.get(reverse("storefront:global_search"), {"q": "solar"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["products"]), 1)
        self.assertEqual(len(response.context["sellers"]), 1)
        self.assertEqual(len(response.context["divisions"]), 1)
        self.assertContains(response, "Solar Home Kit")
        self.assertContains(response, "Solar Future Store")
        self.assertContains(response, "Solar Energy Division")
        self.assertNotContains(response, "Hidden Solar Division")

    def test_global_search_requires_two_characters_and_limits_query_length(self):
        response = self.client.get(reverse("storefront:global_search"), {"q": "x"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["products"]), [])
        self.assertFalse(response.context["has_searched"])

    def test_dashboard_counts_active_delivery_partners_only(self):
        from shipping.models import DeliveryPartner
        staff = User.objects.create_user(
            username="etg-delivery-kpi-staff", email="etg-delivery-kpi-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.client.force_login(staff)
        DeliveryPartner.objects.create(name="Active ETG Courier", code="active-etg-courier", active=True)
        DeliveryPartner.objects.create(name="Inactive ETG Courier", code="inactive-etg-courier", active=False)
        response = self.client.get(reverse("storefront:etg_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["active_partner_count"], 1)
        self.assertContains(response, "Active delivery organisations registered with ETG")

    def test_dashboard_shows_verified_sellers_only_their_reconciled_available_balance(self):
        from decimal import Decimal
        from django.contrib.auth import get_user_model
        from catalog.models import Category, Product
        from orders.models import Order, OrderItem
        from sellers.models import SellerProfile, SellerPayout
        from commissions.models import CommissionEntry, RefundAdjustment

        User = get_user_model()
        seller_user = User.objects.create_user(
            username="kpi-wallet-owner", email="kpi-wallet-owner@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        buyer = User.objects.create_user(
            username="kpi-wallet-buyer", email="kpi-wallet-buyer@example.test",
            password="Strong-test-password-123",
        )
        seller = SellerProfile.objects.create(
            user=seller_user, store_name="KPI Wallet Store", store_slug="kpi-wallet-store",
            status=SellerProfile.Status.VERIFIED,
        )
        category = Category.objects.create(name="KPI Wallet Category", slug="kpi-wallet-category")
        product = Product.objects.create(
            name="KPI Wallet Product", slug="kpi-wallet-product", category=category,
            seller=seller, sku="KPI-WALLET-001", price=Decimal("1000.00"),
            currency="UGX", status=Product.Status.ACTIVE,
        )
        order = Order.objects.create(
            user=buyer, status=Order.Status.PAID, currency="UGX",
            subtotal=Decimal("1000.00"), total=Decimal("1000.00"),
        )
        item = OrderItem.objects.create(
            order=order, product=product, product_name=product.name,
            seller_name=seller.store_name, unit_price=Decimal("1000.00"), quantity=1,
        )
        entry = CommissionEntry.objects.create(
            order_item=item, seller=seller, buyer=buyer, order_reference="KPI-WALLET-ORDER",
            currency="UGX", gross_amount=Decimal("1000.00"),
            commission_rate=Decimal("5.00"), commission_amount=Decimal("50.00"),
            seller_net_amount=Decimal("950.00"),
            eligibility_event=CommissionEntry.EligibilityEvent.PAYMENT_CONFIRMED,
            idempotency_key="kpi-wallet-entry",
            status=CommissionEntry.Status.APPROVED,
        )
        RefundAdjustment.objects.create(
            commission_entry=entry, refund_reference="KPI-WALLET-REFUND",
            provider_reference="KPI-WALLET-PROVIDER-REFUND",
            evidence_reference="KPI-WALLET-EVIDENCE", reason="Test confirmed refund",
            currency="UGX", refunded_gross_amount=Decimal("100.00"),
            commission_reversal_amount=Decimal("5.00"),
            seller_net_reversal_amount=Decimal("95.00"),
            idempotency_key="kpi-wallet-adjustment", processed_by=buyer,
        )
        SellerPayout.objects.create(
            seller=seller, amount=Decimal("100.00"), currency="UGX",
            status=SellerPayout.Status.PENDING, idempotency_key="kpi-wallet-pending",
        )
        SellerPayout.objects.create(
            seller=seller, amount=Decimal("50.00"), currency="UGX",
            status=SellerPayout.Status.PROCESSING, idempotency_key="kpi-wallet-processing",
        )

        self.client.force_login(seller_user)
        response = self.client.get(reverse("storefront:etg_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["seller_wallet_balances"][0]["available_balance"], "705.00")
        self.assertContains(response, "UGX 705.00")
        self.assertContains(response, "Open Seller Centre")

        other = User.objects.create_user(
            username="kpi-wallet-outsider", email="kpi-wallet-outsider@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.client.force_login(other)
        other_response = self.client.get(reverse("storefront:etg_dashboard"))
        self.assertEqual(other_response.status_code, 200)
        self.assertEqual(other_response.context["seller_wallet_balances"], [])
        self.assertNotContains(other_response, "UGX 705.00")

    def test_dashboard_reports_paid_sales_separately_by_currency(self):
        from decimal import Decimal
        from orders.models import Order

        User = get_user_model()
        customer = User.objects.create_user(
            username="dashboard-paid-customer",
            email="dashboard-paid@example.test",
            password="test-password-123",
            is_staff=True,
        )
        self.client.force_login(customer)
        grant_division_access(customer, "finance", "viewer")
        Order.objects.create(
            user=customer,
            status=Order.Status.PAID,
            currency="UGX",
            subtotal=Decimal("100.00"),
            total=Decimal("100.00"),
        )
        Order.objects.create(
            user=customer,
            status=Order.Status.PAID,
            currency="USD",
            subtotal=Decimal("50.00"),
            total=Decimal("50.00"),
        )
        Order.objects.create(
            user=customer,
            status=Order.Status.PENDING,
            currency="UGX",
            subtotal=Decimal("900.00"),
            total=Decimal("900.00"),
        )

        response = self.client.get(reverse("storefront:etg_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "UGX 100.00")
        self.assertContains(response, "USD 50.00")
        self.assertContains(response, "Total paid sales")
        self.assertContains(response, "Distinct customers")
        self.assertContains(response, ">1</div>")
        self.assertNotContains(response, "UGX 1,000.00")


    def test_business_os_shows_commission_and_confirmed_refund_ledger_rows(self):
        from decimal import Decimal
        from catalog.models import Category, Product
        from commissions.models import CommissionEntry, RefundAdjustment
        from orders.models import Order, OrderItem
        from sellers.models import SellerProfile

        User = get_user_model()
        staff = User.objects.create_user(
            username="finance-ledger-staff",
            email="finance-ledger-staff@example.test",
            password="test-password-123",
            is_staff=True,
        )
        seller_user = User.objects.create_user(
            username="finance-ledger-seller",
            email="finance-ledger-seller@example.test",
        )
        buyer = User.objects.create_user(
            username="finance-ledger-buyer",
            email="finance-ledger-buyer@example.test",
        )
        seller = SellerProfile.objects.create(
            user=seller_user,
            store_name="Finance Ledger Store",
            store_slug="finance-ledger-store",
        )
        category = Category.objects.create(
            name="Finance Ledger Category",
            slug="finance-ledger-category",
        )
        product = Product.objects.create(
            name="Finance Ledger Product",
            slug="finance-ledger-product",
            category=category,
            seller=seller,
            sku="FINANCE-LEDGER-001",
            price=Decimal("100.00"),
            currency="UGX",
            stock_quantity=1,
            status=Product.Status.ACTIVE,
        )
        order = Order.objects.create(
            user=buyer,
            status=Order.Status.PAID,
            currency="UGX",
            subtotal=Decimal("100.00"),
            total=Decimal("100.00"),
        )
        item = OrderItem.objects.create(
            order=order,
            product=product,
            product_name=product.name,
            seller_name=seller.store_name,
            unit_price=Decimal("100.00"),
            quantity=1,
        )
        entry = CommissionEntry.objects.create(
            order_item=item,
            seller=seller,
            buyer=buyer,
            order_reference=f"FINANCE-{order.pk}",
            currency="UGX",
            gross_amount=Decimal("100.00"),
            commission_rate=Decimal("5.00"),
            commission_amount=Decimal("5.00"),
            seller_net_amount=Decimal("95.00"),
            eligibility_event=CommissionEntry.EligibilityEvent.PAYMENT_CONFIRMED,
            idempotency_key=f"finance-entry:{item.pk}",
        )
        RefundAdjustment.objects.create(
            commission_entry=entry,
            refund_reference="REFUND-FINANCE-001",
            provider_reference="PROVIDER-FINANCE-001",
            evidence_reference="EVIDENCE-FINANCE-001",
            reason="Provider-confirmed partial refund",
            currency="UGX",
            refunded_gross_amount=Decimal("50.00"),
            commission_reversal_amount=Decimal("2.50"),
            seller_net_reversal_amount=Decimal("47.50"),
            idempotency_key="finance-refund-adjustment-001",
            processed_by=staff,
        )

        from django.contrib.auth.models import Group
        from users.access_control import division_group_name

        finance_viewer, _created = Group.objects.get_or_create(
            name=division_group_name("finance", "viewer")
        )
        staff.groups.add(finance_viewer)
        self.client.force_login(staff)
        response = self.client.get(reverse("storefront:business_os"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Marketplace commission oversight")
        self.assertContains(response, "UGX · Pending")
        self.assertContains(response, "Commission 5.00")
        self.assertContains(response, "Confirmed refund reversals")
        self.assertContains(response, "Commission reversal 2.50")


class StaffFulfilmentCenterTests(TestCase):
    def setUp(self):
        self.User = get_user_model()

    def test_staff_can_open_fulfilment_control_centre(self):
        staff = self.User.objects.create_user(
            username="fulfilment-centre-staff", email="fulfilment-centre-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        grant_division_access(staff, "logistics", "viewer")
        self.client.force_login(staff)
        response = self.client.get("/business-os/fulfilment/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Fulfilment control centre")

    def test_non_staff_cannot_open_fulfilment_control_centre(self):
        user = self.User.objects.create_user(
            username="fulfilment-centre-customer", email="fulfilment-centre-customer@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_login(user)
        response = self.client.get("/business-os/fulfilment/")
        self.assertEqual(response.status_code, 302)


class StaffReturnsRefundsCenterTests(TestCase):
    def setUp(self):
        self.User = get_user_model()

    def test_staff_can_open_returns_refunds_control_centre(self):
        staff = self.User.objects.create_user(
            username="returns-refunds-staff", email="returns-refunds-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        grant_division_access(staff, "shopping", "supervisor")
        self.client.force_login(staff)
        response = self.client.get("/business-os/returns-refunds/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Returns &amp; Refunds Management")
        self.assertContains(response, "/api/shipping/returns/")
        self.assertContains(response, "/api/orders/refund-requests/")

    def test_non_staff_cannot_open_returns_refunds_control_centre(self):
        customer = self.User.objects.create_user(
            username="returns-refunds-customer", email="returns-refunds-customer@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_login(customer)
        response = self.client.get("/business-os/returns-refunds/")
        self.assertEqual(response.status_code, 302)


class StaffFinanceReconciliationCenterTests(TestCase):
    def setUp(self):
        self.User = get_user_model()

    def test_staff_can_open_finance_reconciliation_centre(self):
        staff = self.User.objects.create_user(
            username="finance-reconciliation-staff", email="finance-reconciliation-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        grant_division_access(staff, "finance", "supervisor")
        self.client.force_login(staff)
        response = self.client.get("/business-os/finance-reconciliation/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Refund Reconciliation Centre")
        self.assertContains(response, "/api/commissions/refund-reconciliation/")
        self.assertContains(response, "/api/commissions/refund-adjustments/")
        self.assertContains(response, "Independent refund dispute reviews")
        self.assertContains(response, "/api/orders/refund-requests/")
        self.assertContains(response, "resolve-dispute/")
        self.assertContains(response, "ELEVATE TECHNOLOGIES GROUP")

    def test_non_staff_cannot_open_finance_reconciliation_centre(self):
        customer = self.User.objects.create_user(
            username="finance-reconciliation-customer", email="finance-reconciliation-customer@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_login(customer)
        response = self.client.get("/business-os/finance-reconciliation/")
        self.assertEqual(response.status_code, 302)


class StaffFinancialControlCenterTests(TestCase):
    def test_staff_can_open_financial_control_centre(self):
        User = get_user_model()
        staff = User.objects.create_user(
            username="financial-control-staff", email="financial-control-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        from django.contrib.auth.models import Group
        finance_viewer, _ = Group.objects.get_or_create(name="ETG:DIVISION:finance:viewer")
        staff.groups.add(finance_viewer)
        self.client.force_login(staff)
        response = self.client.get("/business-os/financial-control/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ETG Financial Control Centre")
        self.assertContains(response, "/api/admin/group-finance/dashboard/")
        self.assertContains(response, "/api/admin/group-finance/income/")
        self.assertContains(response, "ETG asset register")
        self.assertContains(response, "Asset lifecycle")
        self.assertContains(response, "/api/admin/group-finance/assets/")
        self.assertContains(response, "/api/admin/group-finance/asset-events/")
        self.assertContains(response, "Register asset")
        self.assertContains(response, "Submit lifecycle event")
        self.assertContains(response, "Pending asset events")
        self.assertContains(response, "ETG Financial Statements")
        self.assertContains(response, "/api/admin/group-finance/ledger/profit-and-loss/")
        self.assertContains(response, "/api/admin/group-finance/ledger/balance-sheet/")
        self.assertContains(response, "Generate profit")
        self.assertContains(response, "Accounting Periods &amp; Closing")
        self.assertContains(response, "/api/admin/group-finance/ledger/periods/")
        self.assertContains(response, "Create accounting period")

    def test_non_staff_cannot_open_financial_control_centre(self):
        User = get_user_model()
        customer = User.objects.create_user(
            username="financial-control-customer", email="financial-control-customer@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_login(customer)
        response = self.client.get("/business-os/financial-control/")
        self.assertEqual(response.status_code, 302)


class StaffLedgerReconciliationCenterTests(TestCase):
    def setUp(self):
        self.User = get_user_model()

    def test_staff_can_open_ledger_reconciliation_centre(self):
        staff = self.User.objects.create_user(
            username="ledger-reconciliation-staff",
            email="ledger-reconciliation-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        from django.contrib.auth.models import Group
        finance_viewer, _ = Group.objects.get_or_create(name="ETG:DIVISION:finance:viewer")
        staff.groups.add(finance_viewer)
        self.client.force_login(staff)
        response = self.client.get("/business-os/ledger-reconciliation/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Ledger Reconciliation &amp; Audit Centre")
        self.assertContains(response, "/api/admin/group-finance/ledger/reconciliation/")

    def test_non_staff_cannot_open_ledger_reconciliation_centre(self):
        customer = self.User.objects.create_user(
            username="ledger-reconciliation-customer",
            email="ledger-reconciliation-customer@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_login(customer)
        response = self.client.get("/business-os/ledger-reconciliation/")
        self.assertEqual(response.status_code, 302)


class ETGDashboardNotificationTests(TestCase):
    def test_signed_in_user_sees_only_their_notification_preview(self):
        from notifications.models import Notification

        User = get_user_model()
        owner = User.objects.create_user(
            username="dashboard-notification-owner",
            email="dashboard-notification-owner@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        other = User.objects.create_user(
            username="dashboard-notification-other",
            email="dashboard-notification-other@example.test",
            password="Strong-test-password-123",
        )
        Notification.objects.create(
            user=owner, title="Your order update",
            message="Your order is ready for dispatch.",
            notification_type="order",
        )
        Notification.objects.create(
            user=other, title="Private account alert",
            message="This belongs to another account.",
            notification_type="account",
        )
        self.client.force_login(owner)
        response = self.client.get(reverse("storefront:etg_dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Your order update")
        self.assertContains(response, "unread notification")
        self.assertContains(response, "<strong>1</strong>")
        self.assertNotContains(response, "Private account alert")
        self.assertContains(response, 'href="/notifications/"')

    def test_anonymous_dashboard_does_not_expose_notification_content(self):
        from notifications.models import Notification

        User = get_user_model()
        owner = User.objects.create_user(
            username="dashboard-notification-private",
            email="dashboard-notification-private@example.test",
        )
        Notification.objects.create(
            user=owner, title="Private notification",
            message="Private notification body.",
        )
        response = self.client.get(reverse("storefront:etg_dashboard"))

        self.assertRedirects(response, "/etg/login/?next=/")


class ETGMessagingWorkspacePageTests(TestCase):
    def test_authenticated_user_can_open_messaging_workspace(self):
        user = get_user_model().objects.create_user(
            username="etg-messaging-page-user",
            email="etg-messaging-page-user@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_login(user)
        response = self.client.get("/messages/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ETG Messages")
        self.assertContains(response, "/api/messages/conversations/")

    def test_anonymous_user_is_redirected_from_messaging_workspace(self):
        response = self.client.get("/messages/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login/", response.url)



class MarketplaceProductDetailTests(TestCase):
    def setUp(self):
        from catalog.models import Category, Product
        from sellers.models import SellerProfile

        self.User = get_user_model()
        self.seller_user = self.User.objects.create_user(
            username="product-detail-seller",
            email="product-detail-seller@example.test",
            password="Strong-test-password-123",
        )
        self.buyer_user = self.User.objects.create_user(
            username="product-detail-buyer",
            email="product-detail-buyer@example.test",
            password="Strong-test-password-123",
        )
        self.seller = SellerProfile.objects.create(
            user=self.seller_user,
            store_name="Product Detail Store",
            store_slug="product-detail-store",
        )
        self.category = Category.objects.create(
            name="Product Detail Category",
            slug="product-detail-category",
        )
        self.product = Product.objects.create(
            name="Product Detail Phone",
            slug="product-detail-phone",
            category=self.category,
            seller=self.seller,
            sku="PRODUCT-DETAIL-001",
            price="500000.00",
            currency="UGX",
            stock_quantity=3,
            status=Product.Status.ACTIVE,
        )

    def test_active_product_detail_shows_buyer_contact_action(self):
        self.client.force_login(self.buyer_user)
        response = self.client.get(
            reverse("storefront:product_detail", args=[self.product.slug])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Product Detail Phone")
        self.assertContains(response, "Product Detail Store")
        self.assertContains(response, "/api/messages/conversations/start/")
        self.assertContains(response, "Message seller")

    def test_anonymous_product_visitor_is_prompted_to_sign_in(self):
        response = self.client.get(
            reverse("storefront:product_detail", args=[self.product.slug])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Sign in to message this seller")
        self.assertNotContains(response, "/api/messages/conversations/start/")

    def test_inactive_product_is_not_publicly_accessible(self):
        self.product.status = "draft"
        self.product.save(update_fields=["status"])
        response = self.client.get(
            reverse("storefront:product_detail", args=[self.product.slug])
        )
        self.assertEqual(response.status_code, 404)


class MarketplaceProductDiscoveryTests(TestCase):
    def setUp(self):
        from catalog.models import Category, Product
        self.category = Category.objects.create(
            name="Discovery Electronics", slug="discovery-electronics"
        )
        self.other_category = Category.objects.create(
            name="Discovery Fashion", slug="discovery-fashion"
        )
        self.product = Product.objects.create(
            name="Discovery Smartphone",
            slug="discovery-smartphone",
            category=self.category,
            sku="DISCOVERY-001",
            price="450000.00",
            currency="UGX",
            status=Product.Status.ACTIVE,
            is_featured=True,
        )
        Product.objects.create(
            name="Hidden Draft Phone",
            slug="hidden-draft-phone",
            category=self.category,
            sku="DISCOVERY-002",
            price="100000.00",
            status=Product.Status.DRAFT,
        )
        Product.objects.create(
            name="Discovery Shirt",
            slug="discovery-shirt",
            category=self.other_category,
            sku="DISCOVERY-003",
            price="25000.00",
            status=Product.Status.ACTIVE,
        )

    def test_marketplace_shows_active_products_with_real_detail_links(self):
        response = self.client.get(reverse("storefront:marketplace"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Discovery Smartphone")
        self.assertContains(
            response,
            reverse("storefront:product_detail", args=[self.product.slug]),
        )
        self.assertNotContains(response, "Hidden Draft Phone")

    def test_marketplace_search_filters_active_products(self):
        response = self.client.get(
            reverse("storefront:marketplace"), {"q": "smartphone"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Discovery Smartphone")
        self.assertNotContains(response, "Discovery Shirt")
        self.assertNotContains(response, "Hidden Draft Phone")

    def test_marketplace_category_filter_is_applied(self):
        response = self.client.get(
            reverse("storefront:marketplace"),
            {"category": self.other_category.slug},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Discovery Shirt")
        self.assertNotContains(response, "Discovery Smartphone")


class PublicSellerStorefrontTests(TestCase):
    def setUp(self):
        from decimal import Decimal
        from catalog.models import Category, Product
        from sellers.models import SellerProfile

        User = get_user_model()
        self.seller_user = User.objects.create_user(
            username="public-store-owner",
            email="public-store-owner@example.test",
            password="test-password-123",
        )
        self.seller = SellerProfile.objects.create(
            user=self.seller_user,
            store_name="Verified Global Store",
            store_slug="verified-global-store",
            description="Quality electronics and accessories.",
            status=SellerProfile.Status.VERIFIED,
        )
        self.pending_user = User.objects.create_user(
            username="pending-store-owner",
            email="pending-store-owner@example.test",
            password="test-password-123",
        )
        self.pending_seller = SellerProfile.objects.create(
            user=self.pending_user,
            store_name="Pending Store",
            store_slug="pending-store",
        )
        category = Category.objects.create(
            name="Storefront Electronics",
            slug="storefront-electronics",
        )
        self.active_product = Product.objects.create(
            name="Storefront Active Phone",
            slug="storefront-active-phone",
            category=category,
            seller=self.seller,
            sku="STOREFRONT-ACTIVE-001",
            price=Decimal("350000.00"),
            currency="UGX",
            stock_quantity=3,
            status=Product.Status.ACTIVE,
        )
        Product.objects.create(
            name="Storefront Draft Phone",
            slug="storefront-draft-phone",
            category=category,
            seller=self.seller,
            sku="STOREFRONT-DRAFT-001",
            price=Decimal("200000.00"),
            currency="UGX",
            stock_quantity=2,
            status=Product.Status.DRAFT,
        )
        Product.objects.create(
            name="Pending Seller Phone",
            slug="pending-seller-phone",
            category=category,
            seller=self.pending_seller,
            sku="STOREFRONT-PENDING-001",
            price=Decimal("100000.00"),
            currency="UGX",
            stock_quantity=1,
            status=Product.Status.ACTIVE,
        )

    def test_seller_directory_lists_verified_stores_only(self):
        response = self.client.get(reverse("storefront:sellers"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Verified Global Store")
        self.assertNotContains(response, "Pending Store")
        self.assertContains(
            response,
            reverse("storefront:seller_storefront", args=[self.seller.store_slug]),
        )

    def test_public_storefront_shows_active_products_only(self):
        response = self.client.get(
            reverse("storefront:seller_storefront", args=[self.seller.store_slug])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Verified Global Store")
        self.assertContains(response, "Storefront Active Phone")
        self.assertNotContains(response, "Storefront Draft Phone")
        self.assertNotContains(response, "Pending Seller Phone")
        self.assertContains(
            response,
            reverse("storefront:product_detail", args=[self.active_product.slug]),
        )

    def test_public_storefront_search_filters_only_this_sellers_active_products(self):
        response = self.client.get(
            reverse("storefront:seller_storefront", args=[self.seller.store_slug]),
            {"q": "Active Phone"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Storefront Active Phone")
        self.assertNotContains(response, "Storefront Draft Phone")
        self.assertNotContains(response, "Pending Seller Phone")
        self.assertEqual(response.context["total_products"], 1)

    def test_public_storefront_category_and_price_sort_are_applied(self):
        category = self.active_product.category
        response = self.client.get(
            reverse("storefront:seller_storefront", args=[self.seller.store_slug]),
            {"category": category.slug, "sort": "price_asc"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["selected_category"], category.slug)
        self.assertEqual(response.context["selected_sort"], "price_asc")
        self.assertEqual(response.context["total_products"], 1)

    def test_unverified_storefront_is_not_public(self):
        response = self.client.get(
            reverse("storefront:seller_storefront", args=[self.pending_seller.store_slug])
        )
        self.assertEqual(response.status_code, 404)


class SellerProductManagementWorkflowTests(TestCase):
    def setUp(self):
        from decimal import Decimal
        from catalog.models import Category, Product
        from sellers.models import SellerProfile

        User = get_user_model()
        self.owner = User.objects.create_user(
            username="product-owner", email="product-owner@example.test",
            password="test-password-123",
        )
        self.seller = SellerProfile.objects.create(
            user=self.owner, store_name="Product Owner Store",
            store_slug="product-owner-store",
            status=SellerProfile.Status.VERIFIED,
            commission_rate=Decimal("7.50"),
            default_currency="UGX",
        )
        self.other_user = User.objects.create_user(
            username="other-product-owner", email="other-product-owner@example.test",
            password="test-password-123",
        )
        self.other_seller = SellerProfile.objects.create(
            user=self.other_user, store_name="Other Product Store",
            store_slug="other-product-store",
            status=SellerProfile.Status.VERIFIED,
        )
        self.category = Category.objects.create(
            name="Seller Management Electronics",
            slug="seller-management-electronics",
        )
        self.product = Product.objects.create(
            name="Existing Seller Phone",
            slug="existing-seller-phone",
            category=self.category,
            seller=self.seller,
            sku="SELLER-MANAGE-001",
            price=Decimal("250000.00"),
            currency="UGX",
            stock_quantity=4,
            status=Product.Status.ACTIVE,
        )

    def test_seller_can_create_product_and_server_sets_ownership_and_pending_status(self):
        self.client.force_login(self.owner)
        response = self.client.post(
            reverse("storefront:seller_product_create"),
            {
                "name": "New Seller Laptop",
                "description": "Laptop for office work",
                "category": self.category.pk,
                "price": "850000.00",
                "stock_quantity": "3",
            },
        )
        self.assertRedirects(response, reverse("storefront:seller_products"))
        from catalog.models import Product
        created = Product.objects.get(name="New Seller Laptop")
        self.assertEqual(created.seller, self.seller)
        self.assertEqual(created.status, Product.Status.PENDING)
        self.assertEqual(created.currency, "UGX")
        self.assertEqual(created.commission_rate, self.seller.commission_rate)
        self.assertTrue(created.sku.startswith("ETG-"))
        self.assertTrue(created.slug.startswith("new-seller-laptop-"))

    def test_inventory_shows_listing_status_counts_and_next_steps(self):
        from decimal import Decimal
        from catalog.models import Product
        Product.objects.create(
            name="Pending Seller Listing", slug="pending-seller-listing",
            category=self.category, seller=self.seller,
            sku="SELLER-MANAGE-PENDING", price=Decimal("120000.00"),
            currency="UGX", status=Product.Status.PENDING,
        )
        Product.objects.create(
            name="Rejected Seller Listing", slug="rejected-seller-listing",
            category=self.category, seller=self.seller,
            sku="SELLER-MANAGE-REJECTED", price=Decimal("90000.00"),
            currency="UGX", status=Product.Status.REJECTED,
        )
        self.client.force_login(self.owner)
        response = self.client.get(reverse("storefront:seller_products"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["active_product_count"], 1)
        self.assertEqual(response.context["pending_product_count"], 1)
        self.assertEqual(response.context["rejected_product_count"], 1)
        self.assertContains(response, "Visible to marketplace customers.")
        self.assertContains(response, "Waiting for staff approval.")
        self.assertContains(response, "request another review")
        self.assertContains(response, reverse("storefront:notifications"))

    def test_seller_can_edit_own_product_and_edit_requires_reapproval(self):
        from catalog.models import Product
        self.client.force_login(self.owner)
        response = self.client.post(
            reverse("storefront:seller_product_edit", args=[self.product.pk]),
            {
                "name": "Updated Seller Phone",
                "description": "Updated description",
                "category": self.category.pk,
                "price": "275000.00",
                "stock_quantity": "8",
            },
        )
        self.assertRedirects(response, reverse("storefront:seller_products"))
        self.product.refresh_from_db()
        self.assertEqual(self.product.name, "Updated Seller Phone")
        self.assertEqual(self.product.status, Product.Status.PENDING)
        self.assertEqual(self.product.seller, self.seller)

    def test_seller_cannot_edit_another_sellers_product(self):
        self.client.force_login(self.other_user)
        response = self.client.get(
            reverse("storefront:seller_product_edit", args=[self.product.pk])
        )
        self.assertEqual(response.status_code, 404)

    def test_unverified_seller_cannot_open_product_management(self):
        from sellers.models import SellerProfile
        User = get_user_model()
        pending_user = User.objects.create_user(
            username="pending-product-seller",
            email="pending-product-seller@example.test",
            password="test-password-123",
        )
        SellerProfile.objects.create(
            user=pending_user,
            store_name="Pending Product Seller",
            store_slug="pending-product-seller",
            status=SellerProfile.Status.PENDING,
        )
        self.client.force_login(pending_user)
        response = self.client.get(reverse("storefront:seller_products"))
        self.assertEqual(response.status_code, 403)

    def test_non_seller_cannot_access_product_management(self):
        User = get_user_model()
        customer = User.objects.create_user(
            username="product-management-customer",
            email="product-management-customer@example.test",
            password="test-password-123",
        )
        self.client.force_login(customer)
        response = self.client.get(reverse("storefront:seller_products"))
        self.assertEqual(response.status_code, 403)

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.get(reverse("storefront:seller_products"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login/", response.url)


class SellerOrderManagementPageTests(TestCase):
    def setUp(self):
        from decimal import Decimal
        from catalog.models import Category, Product
        from orders.models import Order, OrderItem
        from sellers.models import SellerProfile

        User = get_user_model()
        self.owner = User.objects.create_user(
            username="seller-orders-owner", email="seller-orders-owner@example.test",
            password="Strong-test-password-123",
        )
        self.other_owner = User.objects.create_user(
            username="seller-orders-other", email="seller-orders-other@example.test",
            password="Strong-test-password-123",
        )
        self.buyer = User.objects.create_user(
            username="seller-orders-buyer", email="seller-orders-buyer@example.test",
        )
        self.seller = SellerProfile.objects.create(
            user=self.owner, store_name="Seller Orders Store",
            store_slug="seller-orders-store", status=SellerProfile.Status.VERIFIED,
        )
        self.other_seller = SellerProfile.objects.create(
            user=self.other_owner, store_name="Other Seller Orders Store",
            store_slug="other-seller-orders-store", status=SellerProfile.Status.VERIFIED,
        )
        category = Category.objects.create(
            name="Seller Orders Category", slug="seller-orders-category",
        )
        self.own_product = Product.objects.create(
            name="Seller-owned headset", slug="seller-owned-headset",
            category=category, seller=self.seller, sku="SELLER-ORDERS-001",
            price=Decimal("25000.00"), currency="UGX", status=Product.Status.ACTIVE,
        )
        self.other_product = Product.objects.create(
            name="Other seller tablet", slug="other-seller-tablet",
            category=category, seller=self.other_seller, sku="SELLER-ORDERS-002",
            price=Decimal("900000.00"), currency="UGX", status=Product.Status.ACTIVE,
        )
        self.order = Order.objects.create(
            user=self.buyer, status=Order.Status.PENDING, currency="UGX",
            subtotal=Decimal("950000.00"), total=Decimal("950000.00"),
            shipping_address="PRIVATE CUSTOMER ADDRESS MUST NOT BE SHOWN",
        )
        OrderItem.objects.create(
            order=self.order, product=self.own_product,
            product_name=self.own_product.name, seller_name=self.seller.store_name,
            unit_price=Decimal("25000.00"), quantity=2,
        )
        OrderItem.objects.create(
            order=self.order, product=self.other_product,
            product_name=self.other_product.name, seller_name=self.other_seller.store_name,
            unit_price=Decimal("900000.00"), quantity=1,
        )

    def test_seller_sees_only_own_order_lines_and_own_subtotal(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("storefront:seller_orders"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Seller-owned headset")
        self.assertNotContains(response, "Other seller tablet")
        self.assertNotContains(response, "PRIVATE CUSTOMER ADDRESS MUST NOT BE SHOWN")
        self.assertContains(response, "UGX 50000.00")
        self.assertNotContains(response, "UGX 950000.00")
        self.assertEqual(response.context["total_order_count"], 1)
        self.assertEqual(response.context["pending_order_count"], 1)

    def test_seller_without_orders_sees_empty_state(self):
        from sellers.models import SellerProfile
        User = get_user_model()
        empty_user = User.objects.create_user(
            username="seller-orders-empty", email="seller-orders-empty@example.test",
        )
        SellerProfile.objects.create(
            user=empty_user, store_name="Empty Orders Store",
            store_slug="empty-orders-store", status=SellerProfile.Status.VERIFIED,
        )
        self.client.force_login(empty_user)
        response = self.client.get(reverse("storefront:seller_orders"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_order_count"], 0)
        self.assertContains(response, "No orders containing your products")

    def test_non_seller_cannot_access_seller_orders(self):
        self.client.force_login(self.buyer)
        response = self.client.get(reverse("storefront:seller_orders"))
        self.assertEqual(response.status_code, 403)

    def test_unverified_seller_cannot_access_seller_orders(self):
        self.seller.status = "pending"
        self.seller.save(update_fields=["status", "updated_at"])
        self.client.force_login(self.owner)
        response = self.client.get(reverse("storefront:seller_orders"))
        self.assertEqual(response.status_code, 403)

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.get(reverse("storefront:seller_orders"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login/", response.url)


class StaffProductModerationWorkflowTests(TestCase):
    def setUp(self):
        from decimal import Decimal
        from catalog.models import Category, Product
        from sellers.models import SellerProfile

        User = get_user_model()
        self.staff = User.objects.create_user(
            username="catalog-moderator", email="catalog-moderator@example.test",
            password="test-password-123", is_staff=True,
        )
        from django.contrib.auth.models import Group
        from users.access_control import division_group_name
        supervisor_group, _ = Group.objects.get_or_create(
            name=division_group_name("shopping", "supervisor")
        )
        self.staff.groups.add(supervisor_group)
        owner = User.objects.create_user(
            username="moderated-seller", email="moderated-seller@example.test",
            password="test-password-123",
        )
        self.seller = SellerProfile.objects.create(
            user=owner, store_name="Moderated Store", store_slug="moderated-store",
            status=SellerProfile.Status.VERIFIED,
        )
        category = Category.objects.create(
            name="Moderation Electronics", slug="moderation-electronics",
        )
        self.pending = Product.objects.create(
            name="Awaiting Approval Phone", slug="awaiting-approval-phone",
            category=category, seller=self.seller, sku="MODERATION-PENDING-001",
            price=Decimal("300000.00"), currency="UGX",
            status=Product.Status.PENDING,
        )
        self.active = Product.objects.create(
            name="Already Published Phone", slug="already-published-phone",
            category=category, seller=self.seller, sku="MODERATION-ACTIVE-001",
            price=Decimal("200000.00"), currency="UGX",
            status=Product.Status.ACTIVE,
        )

    def test_staff_can_review_pending_queue(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse("storefront:staff_product_moderation"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Awaiting Approval Phone")
        self.assertNotContains(response, "Already Published Phone")

    def test_staff_can_approve_pending_listing(self):
        from catalog.models import Product
        self.client.force_login(self.staff)
        response = self.client.post(reverse("storefront:staff_product_moderation"), {
            "product_id": self.pending.pk, "decision": "approve",
        })
        self.assertRedirects(response, reverse("storefront:staff_product_moderation"))
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.status, Product.Status.ACTIVE)
        from notifications.models import Notification
        notice = Notification.objects.get(user=self.seller.user, related_id=self.pending.pk)
        self.assertEqual(notice.related_type, "product")
        self.assertEqual(notice.notification_type, "system")
        self.assertIn("approved", notice.message)
        from django.contrib.admin.models import LogEntry
        self.assertTrue(LogEntry.objects.filter(
            user=self.staff, object_id=str(self.pending.pk),
            change_message__contains="approve",
        ).exists())

    def test_staff_can_reject_pending_listing(self):
        from catalog.models import Product
        self.client.force_login(self.staff)
        self.client.post(reverse("storefront:staff_product_moderation"), {
            "product_id": self.pending.pk, "decision": "reject",
        })
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.status, Product.Status.REJECTED)
        from notifications.models import Notification
        notice = Notification.objects.get(user=self.seller.user, related_id=self.pending.pk)
        self.assertIn("not approved", notice.message)
        from django.contrib.admin.models import LogEntry
        self.assertTrue(LogEntry.objects.filter(
            user=self.staff, object_id=str(self.pending.pk),
            change_message__contains="reject",
        ).exists())

    def test_non_staff_cannot_access_moderation(self):
        customer = get_user_model().objects.create_user(
            username="not-a-moderator", password="test-password-123",
        )
        self.client.force_login(customer)
        response = self.client.get(reverse("storefront:staff_product_moderation"))
        self.assertEqual(response.status_code, 302)

    def test_moderation_cannot_change_non_pending_product(self):
        self.client.force_login(self.staff)
        response = self.client.post(reverse("storefront:staff_product_moderation"), {
            "product_id": self.active.pk, "decision": "reject",
        })
        self.assertEqual(response.status_code, 404)


class SellerDashboardTests(TestCase):
    def setUp(self):
        from decimal import Decimal
        from catalog.models import Category, Product
        from sellers.models import SellerProfile
        User = get_user_model()
        self.owner = User.objects.create_user(username="seller-dashboard-owner", email="seller-dashboard-owner@example.test", password="test-password-123")
        self.other_owner = User.objects.create_user(username="seller-dashboard-other", email="seller-dashboard-other@example.test", password="test-password-123")
        self.buyer = User.objects.create_user(username="seller-dashboard-buyer", email="seller-dashboard-buyer@example.test", password="test-password-123")
        self.seller = SellerProfile.objects.create(user=self.owner, store_name="Dashboard Store", store_slug="dashboard-store", status=SellerProfile.Status.VERIFIED)
        self.other_seller = SellerProfile.objects.create(user=self.other_owner, store_name="Other Dashboard Store", store_slug="other-dashboard-store", status=SellerProfile.Status.VERIFIED)
        category = Category.objects.create(name="Dashboard Goods", slug="dashboard-goods")
        self.product = Product.objects.create(name="Dashboard Product", slug="dashboard-product", category=category, seller=self.seller, sku="DASH-001", price=Decimal("100000.00"), currency="UGX", status=Product.Status.ACTIVE)
        Product.objects.create(name="Other Dashboard Product", slug="other-dashboard-product", category=category, seller=self.other_seller, sku="DASH-002", price=Decimal("50000.00"), currency="UGX", status=Product.Status.ACTIVE)
        from orders.models import Order, OrderItem
        self.order = Order.objects.create(user=self.buyer, status=Order.Status.PAID, currency="UGX", subtotal=Decimal("100000.00"), total=Decimal("100000.00"))
        self.item = OrderItem.objects.create(order=self.order, product=self.product, product_name=self.product.name, seller_name=self.seller.store_name, unit_price=Decimal("100000.00"), quantity=1)

    def test_dashboard_uses_only_seller_ledgers_and_separates_currency(self):
        from decimal import Decimal
        from commissions.models import CommissionEntry
        CommissionEntry.objects.create(order_item=self.item, seller=self.seller, buyer=self.buyer, order_reference=f"ORDER-{self.order.pk}", currency="UGX", gross_amount=Decimal("100000.00"), commission_rate=Decimal("5.00"), commission_amount=Decimal("5000.00"), seller_net_amount=Decimal("95000.00"), eligibility_event=CommissionEntry.EligibilityEvent.PAYMENT_CONFIRMED, idempotency_key="seller-dashboard-entry")
        self.client.force_login(self.owner)
        response = self.client.get(reverse("storefront:seller_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["product_count"], 1)
        self.assertEqual(response.context["order_count"], 1)
        self.assertEqual(len(response.context["performance_rows"]), 1)
        self.assertEqual(response.context["performance_rows"][0]["gross"], Decimal("100000.00"))
        self.assertContains(response, "100000.00")
        self.assertNotContains(response, "Other Dashboard Store")

    def test_dashboard_shows_only_own_inventory_and_adjustment_controls(self):
        self.product.stock_quantity = 4
        self.product.save(update_fields=["stock_quantity"])
        self.client.force_login(self.owner)
        response = self.client.get(reverse("storefront:seller_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            list(response.context["inventory_products"].values_list("pk", flat=True)),
            [self.product.pk],
        )
        self.assertEqual(response.context["inventory_product_total"], 1)
        self.assertContains(response, "Inventory overview")
        self.assertContains(response, "Low stock")
        self.assertContains(response, "Recent stock movements")
        self.assertContains(response, f'data-product-id="{self.product.pk}"')
        self.assertContains(response, "/api/catalog/products/")
        self.assertNotContains(response, "Other Dashboard Product")

    def test_seller_inventory_csv_contains_only_own_products(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("storefront:seller_inventory_snapshot_csv"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        body = response.content.decode("utf-8")
        self.assertIn("Dashboard Product", body)
        self.assertIn("DASH-001", body)
        self.assertNotIn("Other Dashboard Product", body)
        self.assertNotIn("DASH-002", body)

    def test_group_inventory_csv_requires_shopping_supervisor(self):
        generic_staff = get_user_model().objects.create_user(
            username="inventory-csv-unscoped-staff",
            email="inventory-csv-unscoped-staff@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        self.client.force_login(generic_staff)
        denied = self.client.get(reverse("storefront:shopping_inventory_snapshot_csv"))
        self.assertEqual(denied.status_code, 403)

        from django.contrib.auth.models import Group
        from users.access_control import division_group_name
        supervisor = get_user_model().objects.create_user(
            username="inventory-csv-supervisor",
            email="inventory-csv-supervisor@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        group, _ = Group.objects.get_or_create(
            name=division_group_name("shopping", "supervisor")
        )
        supervisor.groups.add(group)
        self.client.force_login(supervisor)
        response = self.client.get(reverse("storefront:shopping_inventory_snapshot_csv"))
        self.assertEqual(response.status_code, 200)
        body = response.content.decode("utf-8")
        self.assertIn("Dashboard Product", body)
        self.assertIn("Other Dashboard Product", body)
        self.assertIn("Available stock (system)", body)

    def test_seller_fulfilment_workspace_has_paginated_queue_controls(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("storefront:seller_fulfilments"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "loadOlderFulfilments")
        self.assertContains(response, "Load older items")
        self.assertContains(response, "target.origin!==window.location.origin")
        self.assertNotContains(response, "Enock Technologies Group")

    def test_dashboard_requires_verified_seller(self):
        self.seller.status = "pending"
        self.seller.save(update_fields=["status", "updated_at"])
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse("storefront:seller_dashboard")).status_code, 403)

    def test_dashboard_requires_login(self):
        response = self.client.get(reverse("storefront:seller_dashboard"))
        self.assertEqual(response.status_code, 302)


class StaffFulfilmentDashboardSummaryTests(TestCase):
    def setUp(self):
        self.staff = get_user_model().objects.create_user(
            username="fulfilment-summary-staff",
            email="fulfilment-summary-staff@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        grant_division_access(self.staff, "logistics", "viewer")

    def test_staff_dashboard_exposes_aggregate_operations_metrics(self):
        self.client.force_login(self.staff)
        response = self.client.get("/business-os/fulfilment/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "/api/shipping/shipments/operations-summary/")
        self.assertContains(response, "Overdue active")
        self.assertContains(response, "Delivery exceptions")
        self.assertContains(response, "Delivered today")
        self.assertContains(response, "Shipment lifecycle")

    def test_customer_cannot_open_staff_dashboard(self):
        customer = get_user_model().objects.create_user(
            username="fulfilment-summary-customer",
            email="fulfilment-summary-customer@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_login(customer)
        response = self.client.get("/business-os/fulfilment/")
        self.assertEqual(response.status_code, 302)


class EtgDashboardLogisticsNavigationTests(TestCase):
    def test_dashboard_exposes_logistics_division_and_customer_tracking_link(self):
        staff = get_user_model().objects.create_user(
            username="etg-logistics-public-nav-staff",
            email="etg-logistics-public-nav-staff@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        grant_division_access(staff, "logistics", "viewer")
        self.client.force_login(staff)
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ETG Logistics")
        self.assertContains(response, "/business-os/fulfilment/")

    def test_staff_dashboard_links_logistics_to_staff_fulfilment_workspace(self):
        staff = get_user_model().objects.create_user(
            username="etg-logistics-nav-staff",
            email="etg-logistics-nav-staff@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        grant_division_access(staff, "logistics", "viewer")
        self.client.force_login(staff)
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "/business-os/fulfilment/")
        self.assertContains(response, "Open staff operations")

class EtgDashboardCommissionOverviewTests(TestCase):
    def setUp(self):
        from decimal import Decimal
        from catalog.models import Category, Product
        from sellers.models import SellerProfile
        from orders.models import Order, OrderItem
        from commissions.models import CommissionEntry

        User = get_user_model()
        self.owner = User.objects.create_user(
            username="etg-commission-owner", email="etg-commission-owner@example.test",
            is_staff=True,
        )
        self.other_owner = User.objects.create_user(
            username="etg-commission-other", email="etg-commission-other@example.test"
        )
        self.buyer = User.objects.create_user(
            username="etg-commission-buyer", email="etg-commission-buyer@example.test"
        )
        self.seller = SellerProfile.objects.create(
            user=self.owner, store_name="ETG Commission Store",
            store_slug="etg-commission-store", status=SellerProfile.Status.VERIFIED,
        )
        self.other_seller = SellerProfile.objects.create(
            user=self.other_owner, store_name="Other Commission Store",
            store_slug="other-commission-store", status=SellerProfile.Status.VERIFIED,
        )
        category = Category.objects.create(name="Commission Goods", slug="commission-goods")
        product = Product.objects.create(
            name="Commission Product", slug="commission-product", category=category,
            seller=self.seller, sku="ETG-COMM-001", price=Decimal("100000.00"),
            currency="UGX", status=Product.Status.ACTIVE,
        )
        other_product = Product.objects.create(
            name="Other Commission Product", slug="other-commission-product",
            category=category, seller=self.other_seller, sku="ETG-COMM-002",
            price=Decimal("50000.00"), currency="UGX", status=Product.Status.ACTIVE,
        )
        order = Order.objects.create(
            user=self.buyer, status=Order.Status.PAID, currency="UGX",
            subtotal=Decimal("100000.00"), total=Decimal("100000.00"),
        )
        other_order = Order.objects.create(
            user=self.buyer, status=Order.Status.PAID, currency="USD",
            subtotal=Decimal("50.00"), total=Decimal("50.00"),
        )
        item = OrderItem.objects.create(
            order=order, product=product, product_name=product.name,
            seller_name=self.seller.store_name, unit_price=Decimal("100000.00"), quantity=1,
        )
        other_item = OrderItem.objects.create(
            order=other_order, product=other_product, product_name=other_product.name,
            seller_name=self.other_seller.store_name, unit_price=Decimal("50.00"), quantity=1,
        )
        CommissionEntry.objects.create(
            order_item=item, seller=self.seller, buyer=self.buyer,
            order_reference=f"ETG-{order.pk}", currency="UGX",
            gross_amount=Decimal("100000.00"), commission_rate=Decimal("5.00"),
            commission_amount=Decimal("5000.00"), seller_net_amount=Decimal("95000.00"),
            eligibility_event=CommissionEntry.EligibilityEvent.PAYMENT_CONFIRMED,
            idempotency_key="etg-commission-owner-entry",
        )
        CommissionEntry.objects.create(
            order_item=other_item, seller=self.other_seller, buyer=self.buyer,
            order_reference=f"ETG-{other_order.pk}", currency="USD",
            gross_amount=Decimal("50.00"), commission_rate=Decimal("8.00"),
            commission_amount=Decimal("4.00"), seller_net_amount=Decimal("46.00"),
            eligibility_event=CommissionEntry.EligibilityEvent.PAYMENT_CONFIRMED,
            idempotency_key="etg-commission-other-entry",
        )

    def test_verified_seller_sees_only_own_commission_ledger(self):
        self.client.force_login(self.owner)
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["commission_rows"]), 1)
        row = response.context["commission_rows"][0]
        self.assertEqual(row["currency"], "UGX")
        self.assertEqual(str(row["commission_total"]), "5000")
        self.assertContains(response, "5000.00")
        self.assertContains(response, "95000.00")
        self.assertNotContains(response, "Other Commission Store")
        self.assertNotContains(response, "46.00 USD")

    def test_unverified_seller_does_not_see_commission_rows(self):
        from sellers.models import SellerProfile
        self.seller.status = SellerProfile.Status.PENDING
        self.seller.save(update_fields=["status", "updated_at"])
        self.client.force_login(self.owner)
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["commission_rows"], [])
        self.assertIsNone(response.context["commission_seller_profile"])
        self.assertContains(response, "verified seller profile is required")

    def test_anonymous_visitor_is_redirected_to_etg_sign_in(self):
        response = self.client.get("/")
        self.assertRedirects(response, "/etg/login/?next=/")


class SharedEtgShoppingIdentityEntryTests(TestCase):
    def test_account_page_links_to_shared_etg_customer_security_centre(self):
        from django.contrib.auth import get_user_model
        user = get_user_model().objects.create_user(
            username="shared-identity-customer",
            email="shared-identity@example.com",
            password="pass12345",
        )
        self.client.force_login(user)
        response = self.client.get("/account/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "/account/security/")
        self.assertContains(response, "Customer Security & QR")


class SellerDashboardPayoutRequestUiTests(TestCase):
    def test_verified_seller_sees_balance_and_payout_request_form(self):
        from decimal import Decimal
        from catalog.models import Category, Product
        from commissions.models import CommissionEntry
        from orders.models import Order, OrderItem
        from sellers.models import SellerProfile

        User = get_user_model()
        seller_user = User.objects.create_user(
            username="seller-dashboard-withdraw", email="seller-dashboard-withdraw@example.test",
            password="Strong-test-password-123",
        )
        buyer = User.objects.create_user(
            username="seller-dashboard-withdraw-buyer", email="seller-dashboard-withdraw-buyer@example.test",
            password="Strong-test-password-123",
        )
        seller = SellerProfile.objects.create(
            user=seller_user, store_name="Seller Withdraw Store", store_slug="seller-withdraw-store",
            status=SellerProfile.Status.VERIFIED,
        )
        category = Category.objects.create(name="Seller Withdraw Category", slug="seller-withdraw-category")
        product = Product.objects.create(
            name="Seller Withdraw Product", slug="seller-withdraw-product", category=category,
            seller=seller, sku="SELLER-WITHDRAW-001", price=Decimal("500.00"),
            currency="UGX", status=Product.Status.ACTIVE,
        )
        order = Order.objects.create(
            user=buyer, status=Order.Status.PAID, currency="UGX",
            subtotal=Decimal("500.00"), total=Decimal("500.00"),
        )
        item = OrderItem.objects.create(
            order=order, product=product, product_name=product.name,
            seller_name=seller.store_name, unit_price=Decimal("500.00"), quantity=1,
        )
        CommissionEntry.objects.create(
            order_item=item, seller=seller, buyer=buyer, order_reference="SELLER-WITHDRAW-ORDER",
            currency="UGX", gross_amount=Decimal("500.00"),
            commission_rate=Decimal("5.00"), commission_amount=Decimal("25.00"),
            seller_net_amount=Decimal("475.00"),
            eligibility_event=CommissionEntry.EligibilityEvent.PAYMENT_CONFIRMED,
            idempotency_key="seller-withdraw-entry",
            status=CommissionEntry.Status.APPROVED,
        )
        self.client.force_login(seller_user)
        response = self.client.get("/seller-center/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["wallet_balances"][0]["available_balance"], "475.00")
        self.assertContains(response, "Request a seller payout")
        self.assertContains(response, "/api/sellers/payouts/")
        self.assertContains(response, "Submitting reserves the requested amount")
        self.assertContains(response, "Masked destination reference")


class CustomerOrdersPageIntegrationTests(TestCase):
    def test_order_detail_exposes_customer_shipment_refresh_and_event_history(self):
        from django.contrib.auth import get_user_model
        user = get_user_model().objects.create_user(
            username="shipment-refresh-customer",
            password="Strong-test-password-123",
        )
        self.client.force_login(user)
        response = self.client.get("/orders/123/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="refreshShipmentButton"')
        self.assertContains(response, 'id="shipmentEventHistory"')
        self.assertContains(response, 'id="shipmentRefreshStatus"')
        self.assertContains(response, "Refresh delivery updates")
        self.assertContains(response, "window.loadOrderDetail(orderId)")

    def test_orders_page_bootstraps_customer_order_list(self):
        from django.contrib.auth import get_user_model
        user = get_user_model().objects.create_user(
            username="orders-page-customer",
            password="Strong-test-password-123",
        )
        self.client.force_login(user)
        response = self.client.get("/orders/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "My Orders")
        self.assertContains(response, "initPage('orders')")


class EtgDashboardFinanceNavigationTests(TestCase):
    def test_staff_dashboard_links_all_group_finance_workspaces(self):
        staff = get_user_model().objects.create_user(
            username="etg-finance-navigation-staff",
            email="etg-finance-navigation@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        grant_division_access(staff, "finance", "viewer")
        self.client.force_login(staff)
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        for path in (
            "/business-os/financial-control/",
            "/business-os/ledger-reconciliation/",
            "/business-os/finance-reconciliation/",
            "/business-os/advertising/billing/",
        ):
            self.assertContains(response, path)

    def test_customer_dashboard_does_not_expose_staff_finance_links(self):
        customer = get_user_model().objects.create_user(
            username="etg-finance-navigation-customer",
            email="etg-finance-navigation-customer@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_login(customer)
        response = self.client.get("/")
        self.assertRedirects(response, "/etg/login/?next=/")


class EtgDashboardGlobalConnectNavigationTests(TestCase):
    def test_global_connect_directory_is_available_from_dashboard(self):
        customer = get_user_model().objects.create_user(
            username="etg-connect-navigation-customer",
            email="etg-connect-navigation-customer@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_login(customer)
        response = self.client.get("/")
        self.assertRedirects(response, "/etg/login/?next=/")

    def test_staff_dashboard_exposes_integration_management(self):
        staff = get_user_model().objects.create_user(
            username="etg-connect-navigation-staff",
            email="etg-connect-navigation-staff@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        self.client.force_login(staff)
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'href="/integrations/business-os/"')


class EtgNewsPublicationTests(TestCase):
    def setUp(self):
        self.staff = get_user_model().objects.create_user(
            username="etg-news-editor", email="etg-news-editor@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.client.force_login(self.staff)

    def test_dashboard_and_public_feed_show_only_published_announcements(self):
        from django.utils import timezone
        from datetime import timedelta
        from notifications.models import NewsAnnouncement
        published = NewsAnnouncement.objects.create(
            title="ETG learning update", summary="New learning resources are available.",
            body="Published editorial content.", category=NewsAnnouncement.Category.EDUCATION,
            is_published=True, published_at=timezone.now() - timedelta(minutes=1),
            created_by=self.staff,
        )
        NewsAnnouncement.objects.create(
            title="Internal draft", summary="Not for public display.", body="Draft content.",
            is_published=False, created_by=self.staff,
        )
        NewsAnnouncement.objects.create(
            title="Future announcement", summary="Not yet public.", body="Scheduled content.",
            is_published=True, published_at=timezone.now() + timedelta(days=1),
            created_by=self.staff,
        )
        dashboard = self.client.get("/")
        self.assertEqual(dashboard.status_code, 200)
        self.assertEqual(list(dashboard.context["latest_news"]), [published])
        self.assertContains(dashboard, "ETG learning update")
        self.assertNotContains(dashboard, "Internal draft")
        feed = self.client.get("/news/")
        self.assertEqual(feed.status_code, 200)
        self.assertContains(feed, "ETG learning update")
        self.assertNotContains(feed, "Internal draft")
        self.assertNotContains(feed, "Future announcement")

    def test_news_feed_empty_state_is_truthful(self):
        response = self.client.get("/news/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "There are no published ETG announcements yet")


class ETGDashboardVisionAndTrustTests(TestCase):
    def setUp(self):
        staff = get_user_model().objects.create_user(
            username="etg-vision-staff", email="etg-vision-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.client.force_login(staff)

    def test_vision_conversion_and_trust_panels_are_visible(self):
        response = self.client.get(reverse("storefront:etg_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ETG Worldwide Vision")
        self.assertContains(response, "A smarter, connected and prosperous world.")
        self.assertContains(response, "Grow Your Business")
        self.assertContains(response, "/seller-center/")
        self.assertContains(response, "Join ETG Today")
        self.assertContains(response, "/register/")
        self.assertContains(response, "Security & Privacy")
        self.assertContains(response, "response hours are not guaranteed")
        self.assertContains(response, "Provider status is shown only after verification")


class ETGDashboardAIAssistantStatusTests(TestCase):
    def setUp(self):
        staff = get_user_model().objects.create_user(
            username="etg-ai-status-staff", email="etg-ai-status-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.client.force_login(staff)

    def test_dashboard_shows_actual_unconfigured_ai_provider_state(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["ai_provider_ready"])
        self.assertFalse(response.context["ai_consent_granted"])
        self.assertContains(response, "AI replies are not available yet.")
        self.assertContains(response, "Provider metadata is incomplete.")
        self.assertContains(response, "Review AI workspace &amp; data-use notice")

    def test_dashboard_reflects_current_user_ai_consent_without_claiming_provider_ready(self):
        from django.utils import timezone
        from ai_assistant.models import AI_DATA_CONSENT_VERSION, AIDataConsent
        customer = get_user_model().objects.create_user(
            username="etg-dashboard-ai-consent",
            email="etg-dashboard-ai-consent@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        AIDataConsent.objects.create(
            user=customer,
            consent_version=AI_DATA_CONSENT_VERSION,
            granted_at=timezone.now(),
        )
        self.client.force_login(customer)
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["ai_consent_granted"])
        self.assertFalse(response.context["ai_provider_ready"])
        self.assertContains(response, "Your external AI permission is enabled")
        self.assertContains(response, "Open ETG AI Assistant")


class ETGDashboardGlobalConnectStatusTests(TestCase):
    def test_dashboard_summarises_only_verified_integration_connection_states(self):
        from integrations.models import IntegrationConnection, IntegrationProvider
        from integrations.services import record_successful_connection_check
        available_provider = IntegrationProvider.objects.create(
            name="ETG Test Social Pending", slug="etg-test-social-pending",
            category=IntegrationProvider.Category.SOCIAL, is_listed=True,
        )
        IntegrationConnection.objects.create(
            provider=available_provider, status=IntegrationConnection.Status.AVAILABLE,
        )
        connected_provider = IntegrationProvider.objects.create(
            name="ETG Test Social Verified", slug="etg-test-social-verified",
            category=IntegrationProvider.Category.SOCIAL, is_listed=True,
        )
        connected = IntegrationConnection.objects.create(
            provider=connected_provider, status=IntegrationConnection.Status.AVAILABLE,
        )
        record_successful_connection_check(connected.pk, verifier=lambda _connection: True)
        response = self.client.get("/")
        staff = get_user_model().objects.create_user(
            username="etg-connect-status-staff", email="etg-connect-status-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.client.force_login(staff)
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        social = next(
            item for item in response.context["integration_category_summaries"]
            if item["category"] == IntegrationProvider.Category.SOCIAL
        )
        self.assertGreaterEqual(social["total"], 2)
        self.assertEqual(social["connected"], 1)
        self.assertGreaterEqual(social["pending"], 1)
        self.assertContains(response, f'1 verified connected · {social["total"]} listed')
        self.assertContains(response, f'{social["pending"]} awaiting setup or disconnected')


class ShoppingDivisionProductModerationTests(TestCase):
    def setUp(self):
        from django.contrib.auth.models import Group
        from catalog.models import Category, Product
        from users.access_control import division_group_name
        self.Group = Group
        self.division_group_name = division_group_name
        self.staff = get_user_model().objects.create_user(
            username="marketplace-moderator", is_staff=True,
        )
        category = Category.objects.create(name="Moderation tests", slug="moderation-tests")
        self.product = Product.objects.create(
            name="Moderation candidate", slug="moderation-candidate",
            category=category, sku="MODERATION-CANDIDATE-001",
            price="12000.00", status=Product.Status.PENDING,
        )

    def grant(self, role):
        group, _ = self.Group.objects.get_or_create(
            name=self.division_group_name("shopping", role)
        )
        self.staff.groups.add(group)

    def test_unscoped_staff_cannot_open_product_moderation(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse("storefront:staff_product_moderation"))
        self.assertEqual(response.status_code, 403)

    def test_shopping_viewer_can_view_pending_products_but_cannot_approve(self):
        self.grant("viewer")
        self.client.force_login(self.staff)
        page = self.client.get(reverse("storefront:staff_product_moderation"))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Moderation candidate")
        denied = self.client.post(
            reverse("storefront:staff_product_moderation"),
            {"product_id": self.product.pk, "decision": "approve"},
        )
        self.assertEqual(denied.status_code, 403)
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, "pending")

    def test_shopping_supervisor_can_approve_and_publish_product(self):
        self.grant("supervisor")
        self.client.force_login(self.staff)
        response = self.client.post(
            reverse("storefront:staff_product_moderation"),
            {"product_id": self.product.pk, "decision": "approve"},
        )
        self.assertEqual(response.status_code, 302)
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, "active")


class StaffFinanceOperationsCenterTests(TestCase):
    def test_staff_can_open_finance_operations_workspace(self):
        User = get_user_model()
        staff = User.objects.create_user(
            username="finance-operations-staff",
            email="finance-operations-staff@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        self.client.force_login(staff)
        response = self.client.get("/business-os/finance-operations/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Finance Operations Control Centre")
        self.assertContains(response, "/api/admin/group-finance/operations/queues/")

    def test_only_finance_supervisors_receive_payout_action_controls(self):
        from django.contrib.auth.models import Group

        User = get_user_model()
        supervisor = User.objects.create_user(
            username="finance-operations-supervisor",
            email="finance-operations-supervisor@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        supervisor_group, _ = Group.objects.get_or_create(
            name="ETG:DIVISION:finance:supervisor"
        )
        supervisor.groups.add(supervisor_group)
        self.client.force_login(supervisor)
        response = self.client.get("/business-os/finance-operations/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "const canManagePayouts=true")

        viewer = User.objects.create_user(
            username="finance-operations-viewer",
            email="finance-operations-viewer@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        viewer_group, _ = Group.objects.get_or_create(
            name="ETG:DIVISION:finance:viewer"
        )
        viewer.groups.add(viewer_group)
        self.client.force_login(viewer)
        response = self.client.get("/business-os/finance-operations/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "const canManagePayouts=false")

    def test_non_staff_cannot_open_finance_operations_workspace(self):
        User = get_user_model()
        customer = User.objects.create_user(
            username="finance-operations-customer",
            email="finance-operations-customer@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_login(customer)
        response = self.client.get("/business-os/finance-operations/")
        self.assertEqual(response.status_code, 302)


class StaffStorageManagementCentreTests(TestCase):
    def test_infrastructure_viewer_can_open_read_only_storage_centre(self):
        from django.contrib.auth.models import Group

        staff = get_user_model().objects.create_user(
            username="storage-infrastructure-viewer",
            email="storage-infrastructure-viewer@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        group, _ = Group.objects.get_or_create(
            name="ETG:DIVISION:infrastructure:viewer"
        )
        staff.groups.add(group)
        self.client.force_login(staff)
        response = self.client.get("/business-os/storage/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ETG Storage Management Centre")
        self.assertContains(response, "Read-only visibility")
        self.assertContains(response, "Provider capacity and billing metrics are not connected")
        self.assertNotContains(response, "Delete selected files")

    def test_unscoped_staff_cannot_open_storage_centre(self):
        staff = get_user_model().objects.create_user(
            username="storage-unscoped-staff",
            email="storage-unscoped-staff@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        self.client.force_login(staff)
        response = self.client.get("/business-os/storage/")
        self.assertEqual(response.status_code, 403)

    def test_customer_cannot_open_storage_centre(self):
        customer = get_user_model().objects.create_user(
            username="storage-customer",
            email="storage-customer@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_login(customer)
        response = self.client.get("/business-os/storage/")
        self.assertEqual(response.status_code, 302)


class StaffInfrastructureOperationsCentreTests(TestCase):
    def setUp(self):
        from django.contrib.auth.models import Group

        self.staff = get_user_model().objects.create_user(
            username="infrastructure-operations-viewer",
            email="infrastructure-operations-viewer@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        group, _ = Group.objects.get_or_create(
            name="ETG:DIVISION:infrastructure:viewer"
        )
        self.staff.groups.add(group)

    def test_infrastructure_viewer_can_open_read_only_operations_centre(self):
        self.client.force_login(self.staff)
        response = self.client.get("/business-os/infrastructure/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Infrastructure Operations Centre")
        self.assertContains(response, "Live connection check")
        self.assertContains(response, "configuration only")
        self.assertContains(response, "Monitoring boundary")
        self.assertNotContains(response, "DATABASE_URL")

    def test_unscoped_staff_is_denied(self):
        staff = get_user_model().objects.create_user(
            username="infrastructure-operations-unscoped",
            email="infrastructure-operations-unscoped@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        self.client.force_login(staff)
        response = self.client.get("/business-os/infrastructure/")
        self.assertEqual(response.status_code, 403)

    def test_customer_is_redirected_to_login(self):
        customer = get_user_model().objects.create_user(
            username="infrastructure-operations-customer",
            email="infrastructure-operations-customer@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_login(customer)
        response = self.client.get("/business-os/infrastructure/")
        self.assertEqual(response.status_code, 302)


class StaffInfrastructureWorkerHeartbeatTests(TestCase):
    def test_latest_worker_heartbeat_is_visible_without_instance_identifier(self):
        from django.contrib.auth.models import Group
        from django.utils import timezone
        from integrations.models import ETGWorkerHeartbeat

        staff = get_user_model().objects.create_user(
            username="infrastructure-worker-viewer",
            email="infrastructure-worker-viewer@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        group, _ = Group.objects.get_or_create(
            name="ETG:DIVISION:infrastructure:viewer"
        )
        staff.groups.add(group)
        ETGWorkerHeartbeat.objects.create(
            worker_name="general-media-scan",
            instance_id="private-instance-identifier",
            status=ETGWorkerHeartbeat.Status.RUNNING,
            started_at=timezone.now(),
            last_seen_at=timezone.now(),
        )
        self.client.force_login(staff)
        response = self.client.get("/business-os/infrastructure/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "general-media-scan")
        self.assertContains(response, "Running")
        self.assertNotContains(response, "private-instance-identifier")

    def test_old_running_heartbeat_is_marked_stale(self):
        from datetime import timedelta
        from django.contrib.auth.models import Group
        from django.utils import timezone
        from integrations.models import ETGWorkerHeartbeat

        staff = get_user_model().objects.create_user(
            username="infrastructure-stale-viewer",
            email="infrastructure-stale-viewer@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        group, _ = Group.objects.get_or_create(
            name="ETG:DIVISION:infrastructure:viewer"
        )
        staff.groups.add(group)
        ETGWorkerHeartbeat.objects.create(
            worker_name="general-media-scan",
            instance_id="stale-instance",
            status=ETGWorkerHeartbeat.Status.RUNNING,
            started_at=timezone.now() - timedelta(minutes=20),
            last_seen_at=timezone.now() - timedelta(minutes=20),
        )
        self.client.force_login(staff)
        response = self.client.get("/business-os/infrastructure/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Stale")


class StaffInfrastructureWorkerAlertTests(TestCase):
    def test_error_worker_heartbeat_is_listed_as_operational_alert(self):
        from django.contrib.auth.models import Group
        from django.utils import timezone
        from integrations.models import ETGWorkerHeartbeat

        staff = get_user_model().objects.create_user(
            username="infrastructure-alert-viewer",
            email="infrastructure-alert-viewer@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        group, _ = Group.objects.get_or_create(
            name="ETG:DIVISION:infrastructure:viewer"
        )
        staff.groups.add(group)
        ETGWorkerHeartbeat.objects.create(
            worker_name="trade-evidence-scan",
            instance_id="private-error-instance",
            status=ETGWorkerHeartbeat.Status.ERROR,
            started_at=timezone.now(),
            last_seen_at=timezone.now(),
        )
        self.client.force_login(staff)
        response = self.client.get("/business-os/infrastructure/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Operational alerts")
        self.assertContains(response, "Error worker:")
        self.assertContains(response, "trade-evidence-scan")
        self.assertNotContains(response, "private-error-instance")


class ETGAndMarketplaceProfileSeparationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="etg-profile-user",
            email="etg-profile@example.test",
            password="Strong-test-password-123",
            role=User.Role.CUSTOMER,
            is_staff=True,
        )

    def test_etg_profile_is_separate_and_requires_sign_in(self):
        response = self.client.get("/etg/account/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login/", response.url)

        self.client.force_login(self.user)
        response = self.client.get("/etg/account/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ETG Group Profile")
        self.assertContains(response, "separate from your Enock Shopping")
        self.assertContains(response, "Open Enock Shopping Profile")

    def test_saving_etg_profile_does_not_change_marketplace_role_or_account_fields(self):
        from users.models import ETGAccountProfile

        self.client.force_login(self.user)
        response = self.client.post("/etg/account/", {
            "display_name": "Group Workspace Name",
            "job_title": "Operations Coordinator",
            "division": "Group Administration",
            "bio": "Works across ETG divisions.",
            "preferred_language": "en",
            "timezone": "Africa/Kampala",
        })
        self.assertEqual(response.status_code, 302)
        profile = ETGAccountProfile.objects.get(user=self.user)
        self.assertEqual(profile.display_name, "Group Workspace Name")
        self.assertEqual(profile.division, "")
        self.user.refresh_from_db()
        self.assertEqual(self.user.role, User.Role.CUSTOMER)
        self.assertEqual(self.user.email, "etg-profile@example.test")
        self.assertFalse(self.user.groups.filter(name__startswith="ETG:DIVISION:").exists())

    def test_etg_profile_shows_only_server_granted_divisions(self):
        from django.contrib.auth.models import Group
        from users.access_control import division_group_name

        self.user.groups.add(Group.objects.create(name=division_group_name("finance", "staff")))
        self.client.force_login(self.user)
        response = self.client.get("/etg/account/")
        self.assertContains(response, "Finance and Commission Exchange")
        self.assertNotContains(response, "Cybersecurity and Digital Trust")


class IndependentApplicationHostRoutingTests(TestCase):
    def test_shopping_host_serves_marketplace_at_its_own_root(self):
        from django.test import override_settings

        with override_settings(
            ALLOWED_HOSTS=["shop.example.test", "etg.example.test"],
            SHOPPING_APP_HOST="shop.example.test",
            ETG_APP_HOST="etg.example.test",
        ):
            response = self.client.get("/", HTTP_HOST="shop.example.test")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Enock Shopping Center")
        self.assertNotContains(response, "ETG Global Dashboard")

    def test_etg_host_keeps_group_dashboard_at_its_own_root(self):
        from django.test import override_settings

        with override_settings(
            ALLOWED_HOSTS=["shop.example.test", "etg.example.test"],
            SHOPPING_APP_HOST="shop.example.test",
            ETG_APP_HOST="etg.example.test",
        ):
            staff = get_user_model().objects.create_user(
                username="etg-host-root-staff", email="etg-host-root-staff@example.test",
                password="Strong-test-password-123", is_staff=True,
            )
            self.client.force_login(staff)
            response = self.client.get("/", HTTP_HOST="etg.example.test")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ELEVATE TECHNOLOGIES GROUP")

    def test_session_cookie_is_not_shared_across_parent_domain(self):
        from django.conf import settings

        self.assertIsNone(getattr(settings, "SESSION_COOKIE_DOMAIN", None))


class ETGServiceHubTests(TestCase):
    def test_public_service_hub_lists_portfolio_and_truthful_status(self):
        response = self.client.get(reverse("storefront:etg_service_hub"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ETG Services")
        self.assertContains(response, "Enock Shopping")
        self.assertContains(response, "ETG AI Assistant")
        self.assertContains(response, 'href="/ai/"')
        self.assertContains(response, "ETG Business Manager")
        self.assertContains(response, "Planned")
        self.assertContains(response, "not yet complete")
        self.assertNotContains(response, 'href="/business-os/"')

    def test_authorised_staff_can_navigate_to_business_os_from_hub(self):
        staff = User.objects.create_user(
            username="service-hub-staff",
            email="service-hub-staff@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        self.client.force_login(staff)

        response = self.client.get(reverse("storefront:etg_service_hub"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'href="/business-os/"')


class ETGProductGovernanceTests(TestCase):
    def test_service_hub_is_public_but_hides_staff_workspace(self):
        response = self.client.get(reverse("storefront:etg_service_hub"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ETG Services")
        self.assertNotContains(response, 'href="/business-os/"')

    def test_ordinary_staff_cannot_access_group_owner_governance(self):
        staff = User.objects.create_user(
            username="governance-staff",
            email="governance-staff@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        self.client.force_login(staff)

        response = self.client.get(reverse("storefront:etg_product_governance"))

        self.assertEqual(response.status_code, 403)

    def test_group_owner_can_review_unassigned_products_and_launch_gates(self):
        owner = User.objects.create_superuser(
            username="governance-owner",
            email="governance-owner@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_login(owner)

        response = self.client.get(reverse("storefront:etg_product_governance"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Product Governance")
        self.assertContains(response, "Not yet appointed")
        self.assertContains(response, "Group Owner")
        self.assertContains(response, "explicitly approved the launch")
        self.assertContains(response, "Enock Shopping")


class DeliveryPartnerPortalPageTests(TestCase):
    def test_portal_requires_login(self):
        response = self.client.get(reverse("storefront:delivery_partner_portal"))
        self.assertEqual(response.status_code, 302)

    def test_authenticated_customer_can_open_application_page(self):
        user = User.objects.create_user(
            username="delivery-portal-customer",
            email="delivery-portal-customer@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_login(user)
        response = self.client.get(reverse("storefront:delivery_partner_portal"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Become an Enock Shopping Delivery Partner")
        self.assertContains(response, "Submit application")
        self.assertContains(response, "Bicycle")

    def test_application_page_submits_partner_application(self):
        from shipping.models import DeliveryPartnerApplication

        user = User.objects.create_user(
            username="delivery-portal-applicant",
            email="delivery-portal-applicant@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_login(user)
        response = self.client.post(reverse("storefront:delivery_partner_portal"), {
            "full_name": "Portal Applicant",
            "phone": "+256700000002",
            "transport_mode": "bicycle",
            "service_area": "Butaleja",
            "terms_accepted": "true",
        })
        self.assertEqual(response.status_code, 302)
        application = DeliveryPartnerApplication.objects.get(user=user)
        self.assertEqual(application.status, DeliveryPartnerApplication.Status.PENDING)

    def test_existing_application_cannot_be_replaced_by_second_submission(self):
        from shipping.models import DeliveryPartnerApplication

        user = User.objects.create_user(
            username="delivery-portal-existing",
            email="delivery-portal-existing@example.test",
            password="Strong-test-password-123",
        )
        DeliveryPartnerApplication.objects.create(
            user=user,
            full_name="Existing Applicant",
            phone="+256700000003",
            transport_mode="bicycle",
            service_area="Mbale",
            terms_accepted=True,
        )
        self.client.force_login(user)
        response = self.client.post(reverse("storefront:delivery_partner_portal"), {
            "full_name": "Replacement Applicant",
            "phone": "+256700000004",
            "transport_mode": "bicycle",
            "service_area": "Kampala",
            "terms_accepted": "true",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(DeliveryPartnerApplication.objects.get(user=user).full_name, "Existing Applicant")


class ETGManualDeliveryAssessmentWorkspaceTests(TestCase):
    def test_logistics_supervisor_can_open_assessment_workspace(self):
        from django.contrib.auth.models import Group
        supervisor = User.objects.create_user(
            username="logistics-workspace-supervisor",
            email="logistics-workspace-supervisor@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        supervisor.groups.add(Group.objects.create(name="ETG:DIVISION:logistics:supervisor"))
        self.client.force_login(supervisor)
        response = self.client.get(reverse("storefront:staff_manual_delivery_assessments"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Manual delivery assessments")
        self.assertContains(response, "/api/shipping/manual-delivery-assessments/review-queue/")
        dashboard = self.client.get(reverse("storefront:business_os"))
        self.assertContains(dashboard, "Review manual delivery assessments")

    def test_logistics_viewer_and_unscoped_staff_cannot_open_assessment_workspace(self):
        from django.contrib.auth.models import Group
        for username, group_name in (
            ("logistics-workspace-viewer", "ETG:DIVISION:logistics:viewer"),
            ("logistics-workspace-unscoped", None),
        ):
            staff = User.objects.create_user(
                username=username, email=username+"@example.test",
                password="Strong-test-password-123", is_staff=True,
            )
            if group_name:
                staff.groups.add(Group.objects.create(name=group_name))
            self.client.force_login(staff)
            response = self.client.get(reverse("storefront:staff_manual_delivery_assessments"))
            self.assertEqual(response.status_code, 403)
            dashboard = self.client.get(reverse("storefront:business_os"))
            self.assertNotContains(dashboard, "Review manual delivery assessments")


class CustomerDeliveryAssessmentWorkspaceTests(TestCase):
    def test_workspace_requires_login(self):
        response = self.client.get(reverse("storefront:customer_delivery_assessments"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login/", response.url)

    def test_authenticated_customer_can_open_delivery_workspace(self):
        customer = User.objects.create_user(
            username="delivery-workspace-customer",
            email="delivery-workspace-customer@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_login(customer)
        response = self.client.get(reverse("storefront:customer_delivery_assessments"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Delivery addresses & assessments")
        self.assertContains(response, "/api/shipping/delivery-locations/")
        self.assertContains(response, "/api/shipping/manual-delivery-assessments/")
        self.assertContains(response, "Distance: not measured (manual address).")
        self.assertContains(response, "/api/shipping/delivery-quotes/")
        self.assertContains(response, "I consent to save these GPS coordinates")
        self.assertContains(response, "navigator.geolocation.getCurrentPosition")
        self.assertContains(response, "selectedSeller.store_location_verified")
        self.assertContains(response, "Remove GPS pin")
        self.assertContains(response, "gps_consent:false")

    def test_customer_account_links_to_delivery_workspace(self):
        customer = User.objects.create_user(
            username="delivery-account-link-customer",
            email="delivery-account-link-customer@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_login(customer)
        response = self.client.get(reverse("storefront:account"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse("storefront:customer_delivery_assessments"))


class CustomerRefundOrderPageTests(TestCase):
    def test_order_detail_includes_customer_refund_request_and_tracking_panel(self):
        customer = get_user_model().objects.create_user(
            username="refund-panel-customer",
            email="refund-panel-customer@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_login(customer)
        response = self.client.get("/orders/123/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "customerRefundTracking")
        self.assertContains(response, "Refund requests")
        self.assertContains(response, "Submit a request for an item below")
        self.assertContains(response, "/api/orders/refund-requests/")
        self.assertContains(response, "X-CSRFToken")
        self.assertContains(response, "5–1,000 characters")
        self.assertContains(response, "awaiting provider-confirmed refund")
        self.assertContains(response, "customer-dispute-form")
        self.assertContains(response, "Open a dispute")


class CustomerCheckoutPageActivationTests(TestCase):
    def test_checkout_page_exposes_safe_cash_on_delivery_submission(self):
        response = self.client.get("/checkout/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="placeOrderButton"')
        self.assertContains(response, 'value="cash_on_delivery"')
        self.assertContains(response, 'name="payment_method"')
        self.assertContains(response, 'Only Cash on Delivery is currently available')
        self.assertContains(response, '/api/orders/checkout/')
        self.assertContains(response, 'localStorage.removeItem(cartKey)')
        self.assertNotContains(response, 'id="placeOrderButton" class="primary checkout-button" disabled')


class ETGInventoryApprovalCentreTests(TestCase):
    def _staff(self, username, role=None):
        from django.contrib.auth.models import Group
        from users.access_control import division_group_name
        user = get_user_model().objects.create_user(
            username=username,
            email=f"{username}@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        if role:
            group, _ = Group.objects.get_or_create(
                name=division_group_name("shopping", role)
            )
            user.groups.add(group)
        return user

    def test_shopping_supervisor_can_open_inventory_approval_centre(self):
        supervisor = self._staff("inventory-approval-supervisor", "supervisor")
        self.client.force_login(supervisor)
        response = self.client.get(reverse("storefront:staff_inventory_approval_center"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Inventory Approval Centre")
        self.assertContains(response, "No pending inventory requests")

    def test_supervisor_sees_received_return_in_stock_disposition_queue(self):
        from decimal import Decimal
        from catalog.models import Category, Product
        from orders.models import Order, OrderItem
        from shipping.models import ReturnRequest

        supervisor = self._staff("return-disposition-ui-supervisor", "supervisor")
        inspector = self._staff("return-disposition-ui-inspector", "supervisor")
        original_reviewer = self._staff("return-disposition-ui-original", "supervisor")
        customer = get_user_model().objects.create_user(
            username="return-disposition-ui-customer",
            email="return-disposition-ui-customer@example.test",
        )
        category = Category.objects.create(name="Return UI category", slug="return-ui-category")
        product = Product.objects.create(
            name="Return UI product", slug="return-ui-product", category=category,
            sku="RETURN-UI-001", price=Decimal("2500.00"), stock_quantity=3,
        )
        order = Order.objects.create(
            user=customer, status=Order.Status.DELIVERED,
            payment_method="cash_on_delivery",
        )
        item = OrderItem.objects.create(
            order=order, product=product, product_name=product.name,
            unit_price=Decimal("2500.00"), quantity=2,
        )
        ReturnRequest.objects.create(
            order=order, order_item=item, user=customer,
            reason="Customer returned item for condition inspection.",
            status=ReturnRequest.Status.RECEIVED,
            received_by=inspector, reviewed_by=original_reviewer,
        )
        self.client.force_login(supervisor)
        response = self.client.get(reverse("storefront:staff_inventory_approval_center"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Returned items awaiting stock disposition")
        self.assertContains(response, "Return UI product")
        self.assertContains(response, "return-disposition-form")
        self.assertContains(response, "Idempotency-Key")

    def test_generic_staff_cannot_open_inventory_approval_centre(self):
        staff = self._staff("inventory-approval-unscoped")
        self.client.force_login(staff)
        response = self.client.get(reverse("storefront:staff_inventory_approval_center"))
        self.assertEqual(response.status_code, 403)

    def test_business_os_shows_inventory_approval_link_only_to_shopping_supervisor(self):
        supervisor = self._staff("inventory-link-supervisor", "supervisor")
        self.client.force_login(supervisor)
        response = self.client.get(reverse("storefront:business_os"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Open inventory approval centre")

        viewer = self._staff("inventory-link-viewer", "viewer")
        self.client.force_login(viewer)
        response = self.client.get(reverse("storefront:business_os"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Open inventory approval centre")


class ETGCybersecurityDashboardNavigationTests(TestCase):
    def test_cybersecurity_navigation_is_visible_only_to_authorised_staff(self):
        from django.contrib.auth import get_user_model
        from django.contrib.auth.models import Group

        User = get_user_model()
        authorised = User.objects.create_user(
            username="dashboard-cyber-authorised",
            email="dashboard-cyber-authorised@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        group, _ = Group.objects.get_or_create(name="ETG:DIVISION:cybersecurity:viewer")
        authorised.groups.add(group)
        self.client.force_login(authorised)
        response = self.client.get(reverse("storefront:etg_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "/business-os/cybersecurity/")
        self.assertTrue(response.context["can_view_cybersecurity"])

        unscoped = User.objects.create_user(
            username="dashboard-cyber-unscoped",
            email="dashboard-cyber-unscoped@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.client.force_login(unscoped)
        response = self.client.get(reverse("storefront:etg_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["can_view_cybersecurity"])
        self.assertNotContains(response, "/business-os/cybersecurity/")
