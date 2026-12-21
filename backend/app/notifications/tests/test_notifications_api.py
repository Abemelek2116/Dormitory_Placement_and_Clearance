from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.notifications.models import Notification, NotificationCategory

User = get_user_model()


class NotificationApiTests(TestCase):
    def setUp(self):
        self.first = User.objects.create_user(username="student-one", password="ExamplePass123!", role="STUDENT")
        self.second = User.objects.create_user(username="student-two", password="ExamplePass123!", role="STUDENT")
        self.notification = Notification.objects.create(
            user=self.first,
            category=NotificationCategory.CLEARANCE,
            title="Clearance update",
            message="Your request was approved.",
        )
        self.client = APIClient()

    def test_notification_list_is_scoped_to_current_user(self):
        self.client.force_authenticate(self.second)
        response = self.client.get("/api/v1/notifications/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 0)

    def test_user_can_mark_own_notification_read(self):
        self.client.force_authenticate(self.first)
        response = self.client.post(f"/api/v1/notifications/{self.notification.id}/read/")
        self.assertEqual(response.status_code, 204)
        self.notification.refresh_from_db()
        self.assertIsNotNone(self.notification.read_at)

    def test_user_cannot_mark_another_users_notification_read(self):
        self.client.force_authenticate(self.second)
        response = self.client.post(f"/api/v1/notifications/{self.notification.id}/read/")
        self.assertEqual(response.status_code, 404)
        self.notification.refresh_from_db()
        self.assertIsNone(self.notification.read_at)

    def test_unread_filter_returns_only_unread_notifications_for_current_user(self):
        self.client.force_authenticate(self.first)
        response = self.client.get("/api/v1/notifications/?unread=true")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["id"], str(self.notification.id))

    def test_read_all_updates_only_current_users_notifications(self):
        self.client.force_authenticate(self.first)
        response = self.client.post("/api/v1/notifications/read-all/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["updated"], 1)
        self.notification.refresh_from_db()
        self.assertIsNotNone(self.notification.read_at)
