"""Small transactional helpers for user-scoped notification creation."""

from apps.notifications.models import Notification, NotificationCategory


def notify_user(*, user, title, message, category=NotificationCategory.GENERAL, target_path=""):
    if user is None or not getattr(user, "is_active", False):
        return None
    notification = Notification(
        user=user,
        title=title.strip(),
        message=message.strip(),
        category=category,
        target_path=target_path,
    )
    notification.full_clean()
    notification.save(force_insert=True)
    return notification


def notify_users(*, users, title, message, category=NotificationCategory.GENERAL, target_path=""):
    """Bulk-create the same message for active users, without exposing recipients."""
    active_users = [user for user in users if user is not None and user.is_active]
    return Notification.objects.bulk_create([
        Notification(
            user=user,
            title=title.strip(),
            message=message.strip(),
            category=category,
            target_path=target_path,
        )
        for user in active_users
    ])
