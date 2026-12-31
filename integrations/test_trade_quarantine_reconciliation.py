from datetime import timedelta
from unittest.mock import Mock, patch

from django.core.management import call_command, CommandError
from django.test import SimpleTestCase, override_settings
from django.utils import timezone

from integrations.management.commands.reconcile_trade_quarantine import (
    reconcile_quarantine_objects,
)


class TradeQuarantineReconciliationTests(SimpleTestCase):
    def setUp(self):
        self.client = Mock()
        self.paginator = self.client.get_paginator.return_value
        self.now = timezone.now()
        self.paginator.paginate.return_value = [{
            "Contents": [
                {"Key": "quarantine/linked", "LastModified": self.now - timedelta(days=3)},
                {"Key": "quarantine/orphan-old", "LastModified": self.now - timedelta(days=2)},
                {"Key": "quarantine/orphan-new", "LastModified": self.now - timedelta(hours=2)},
                {"Key": "other-prefix/object", "LastModified": self.now - timedelta(days=3)},
            ]
        }]

    @patch("integrations.management.commands.reconcile_trade_quarantine.TradeEvidenceRecord.objects")
    @override_settings(ETG_TRADE_STORAGE_BUCKET="etg-private-test")
    def test_dry_run_reports_old_orphans_without_deleting(self, objects):
        objects.filter.return_value.values_list.return_value = ["quarantine/linked"]
        report = reconcile_quarantine_objects(client=self.client, now=self.now)
        self.assertEqual(report["listed"], 3)
        self.assertEqual(report["referenced"], 1)
        self.assertEqual(report["too_new"], 1)
        self.assertEqual(report["orphans"], 1)
        self.assertEqual(report["deleted"], 0)
        self.assertEqual(report["orphan_keys"], ["quarantine/orphan-old"])
        self.client.delete_object.assert_not_called()

    @patch("integrations.management.commands.reconcile_trade_quarantine.TradeEvidenceRecord.objects")
    @override_settings(ETG_TRADE_STORAGE_BUCKET="etg-private-test")
    def test_delete_flag_removes_only_old_unreferenced_quarantine_objects(self, objects):
        objects.filter.return_value.values_list.return_value = ["quarantine/linked"]
        report = reconcile_quarantine_objects(
            client=self.client, delete=True, now=self.now
        )
        self.assertEqual(report["deleted"], 1)
        self.client.delete_object.assert_called_once_with(
            Bucket="etg-private-test", Key="quarantine/orphan-old"
        )

    def test_age_threshold_is_bounded(self):
        with self.assertRaises(ValueError):
            reconcile_quarantine_objects(client=self.client, older_than_hours=0)

    @override_settings(
        ETG_TRADE_STORAGE_ENABLED=False,
        ETG_TRADE_STORAGE_BUCKET="",
    )
    def test_management_command_refuses_when_storage_disabled(self):
        with self.assertRaises(CommandError):
            call_command("reconcile_trade_quarantine", stdout=Mock())

    @patch("integrations.management.commands.reconcile_trade_quarantine.verify_private_trade_storage")
    @override_settings(
        ETG_TRADE_STORAGE_ENABLED=True,
        ETG_TRADE_STORAGE_BUCKET="etg-private-test",
    )
    def test_management_command_refuses_unverified_bucket(self, verify):
        verify.return_value = {"ready": False}
        with self.assertRaises(CommandError):
            call_command("reconcile_trade_quarantine", stdout=Mock())
