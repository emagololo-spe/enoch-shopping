from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from .models import Notification
from .services import create_notification


User = get_user_model()


class NotificationAPITests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="notification-owner", email="notification-owner@example.test"
        )
        self.other = User.objects.create_user(
            username="notification-other", email="notification-other@example.test"
        )
        self.first = Notification.objects.create(
            user=self.owner, title="Order update", message="Your item is accepted.",
            notification_type="order", kind="order", related_type="order", related_id=41,
        )
        self.second = Notification.objects.create(
            user=self.owner, title="Another update", message="Your item is ready.",
            notification_type="order", kind="order", related_type="order", related_id=41,
        )
        self.private = Notification.objects.create(
            user=self.other, title="Private update", message="This belongs to another account."
        )
        self.client.force_authenticate(self.owner)

    def test_user_lists_only_own_notifications(self):
        response = self.client.get("/api/notifications/")
        self.assertEqual(response.status_code, 200)
        results = response.data["results"] if isinstance(response.data, dict) else response.data
        self.assertEqual({row["id"] for row in results}, {self.first.pk, self.second.pk})
        self.assertNotIn(self.private.pk, {row["id"] for row in results})

    def test_unread_count_is_scoped_to_authenticated_user(self):
        response = self.client.get("/api/notifications/unread-count/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["unread_count"], 2)
        self.first.is_read = True
        self.first.save(update_fields=["is_read"])
        response = self.client.get("/api/notifications/unread-count/")
        self.assertEqual(response.data["unread_count"], 1)

    def test_notification_serializer_has_no_target_for_unknown_related_record(self):
        from .serializers import NotificationSerializer
        serializer = NotificationSerializer(
            self.first, context={"request": type("Request", (), {"user": self.owner})()}
        )
        self.assertIsNone(serializer.data["target_url"])

    def test_user_cannot_read_another_users_notification(self):
        response = self.client.get(f"/api/notifications/{self.private.pk}/")
        self.assertEqual(response.status_code, 404)

    def test_mark_read_updates_legacy_and_current_flags(self):
        response = self.client.post(f"/api/notifications/{self.first.pk}/mark-read/")
        self.assertEqual(response.status_code, 200)
        self.first.refresh_from_db()
        self.assertTrue(self.first.is_read)
        self.assertTrue(self.first.read)

    def test_mark_all_read_changes_only_current_users_notifications(self):
        response = self.client.post("/api/notifications/mark-all-read/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["updated"], 2)
        self.first.refresh_from_db()
        self.second.refresh_from_db()
        self.private.refresh_from_db()
        self.assertTrue(self.first.is_read and self.first.read)
        self.assertTrue(self.second.is_read and self.second.read)
        self.assertFalse(self.private.is_read or self.private.read)

    def test_mark_all_read_repairs_inconsistent_legacy_read_flags(self):
        self.first.is_read = True
        self.first.read = False
        self.first.save(update_fields=["is_read", "read"])
        response = self.client.post("/api/notifications/mark-all-read/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["updated"], 2)
        self.first.refresh_from_db()
        self.assertTrue(self.first.is_read)
        self.assertTrue(self.first.read)

    def test_clients_cannot_create_notifications_through_read_api(self):
        response = self.client.post("/api/notifications/", {
            "title": "Fake notice", "message": "Client supplied notice."
        }, format="json")
        self.assertEqual(response.status_code, 405)


class NotificationServiceTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="notification-service-user", email="notification-service@example.test"
        )

    def test_service_creates_notification_for_explicit_recipient(self):
        notification = create_notification(
            self.user, "Order update", "Your order item is ready.",
            notification_type="order", related_id=72, related_type="order",
        )
        self.assertEqual(notification.user, self.user)
        self.assertEqual(notification.related_id, 72)
        self.assertEqual(notification.related_type, "order")
        self.assertEqual(notification.kind, "order")

    def test_service_rejects_invalid_notification_type(self):
        with self.assertRaises(ValueError):
            create_notification(self.user, "Title", "Message", notification_type="unknown")

    def test_service_rejects_non_text_fields_without_coercion(self):
        for title, message in (
            (["Title"], "Message"),
            ("Title", {"message": "Message"}),
            ("Title", "Message" + chr(0)),
        ):
            with self.subTest(title=title, message=message):
                with self.assertRaises(ValueError):
                    create_notification(self.user, title, message)
        self.assertFalse(Notification.objects.filter(user=self.user).exists())

    def test_service_rejects_invalid_related_references(self):
        for related_id, related_type in (
            (True, "order"),
            (0, "order"),
            (-1, "order"),
            ("72", "order"),
            (72, ""),
            (None, "order"),
            (72, ["order"]),
        ):
            with self.subTest(related_id=related_id, related_type=related_type):
                with self.assertRaises(ValueError):
                    create_notification(
                        self.user, "Title", "Message",
                        related_id=related_id, related_type=related_type,
                    )
        self.assertFalse(Notification.objects.filter(user=self.user).exists())

    def test_service_accepts_multiline_message_and_normalizes_whitespace(self):
        notification = create_notification(
            self.user, "  Order update  ", "  Your order\\n is ready.  ",
        )
        self.assertEqual(notification.title, "Order update")
        self.assertEqual(notification.message, "Your order\\n is ready.")

    def test_service_ignores_anonymous_recipient(self):
        from django.contrib.auth.models import AnonymousUser
        self.assertIsNone(create_notification(AnonymousUser(), "Title", "Message"))

    def test_authenticated_notification_center_page_renders(self):
        self.client.force_login(self.user)
        response = self.client.get("/notifications/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Notifications")
        self.assertContains(response, "Mark all as read")
        self.assertContains(response, "unreadNotificationTotal")
        self.assertContains(response, "ENOCK SHOPPING")
        self.assertContains(response, "loadOlderNotifications")
        self.assertContains(response, "Load older notifications")
        self.assertContains(response, "target.origin!==window.location.origin")
