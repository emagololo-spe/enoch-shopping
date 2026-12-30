from types import SimpleNamespace

from django.contrib import admin
from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import RequestFactory, TestCase

from sellers.admin import SellerProfileAdmin
from sellers.models import SellerProfile
from users.access_control import division_group_name


User = get_user_model()


class SellerStatusGovernanceTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.owner = User.objects.create_superuser(
            username="seller-status-owner",
            email="seller-status-owner@example.test",
            password="test-password-123",
        )
        self.supervisor = User.objects.create_user(
            username="seller-status-supervisor",
            email="seller-status-supervisor@example.test",
            password="test-password-123",
            is_staff=True,
        )
        group, _ = Group.objects.get_or_create(
            name=division_group_name("shopping", "supervisor")
        )
        self.supervisor.groups.add(group)
        self.seller_user = User.objects.create_user(
            username="seller-status-applicant",
            email="seller-status-applicant@example.test",
            password="test-password-123",
        )
        self.seller = SellerProfile.objects.create(
            user=self.seller_user,
            store_name="Status Governance Store",
            store_slug="status-governance-store",
            status=SellerProfile.Status.PENDING,
        )
        self.model_admin = SellerProfileAdmin(SellerProfile, admin.site)

    def request(self, user):
        request = self.factory.post("/admin/sellers/sellerprofile/")
        request.user = user
        return request

    def test_shopping_supervisor_cannot_edit_seller_status(self):
        fields = self.model_admin.get_readonly_fields(
            self.request(self.supervisor), self.seller,
        )
        self.assertIn("status", fields)

    def test_group_owner_must_use_audited_verification_workflow_not_admin_form(self):
        request = self.request(self.owner)
        fields = self.model_admin.get_readonly_fields(request, self.seller)
        self.assertIn("status", fields)
        self.seller.status = SellerProfile.Status.VERIFIED
        self.model_admin.save_model(
            request, self.seller, SimpleNamespace(), change=True,
        )
        self.seller.refresh_from_db()
        self.assertEqual(self.seller.status, SellerProfile.Status.PENDING)
        self.assertFalse(LogEntry.objects.filter(
            user=self.owner,
            object_id=str(self.seller.pk),
            change_message__contains="changed seller status",
        ).exists())

    def test_non_owner_cannot_bypass_readonly_status_through_save_model(self):
        request = self.request(self.supervisor)
        self.seller.status = SellerProfile.Status.SUSPENDED
        self.model_admin.save_model(
            request, self.seller, SimpleNamespace(), change=True,
        )
        self.seller.refresh_from_db()
        self.assertEqual(self.seller.status, SellerProfile.Status.PENDING)
        self.assertFalse(LogEntry.objects.filter(
            user=self.supervisor,
            object_id=str(self.seller.pk),
            change_message__contains="changed seller status",
        ).exists())
