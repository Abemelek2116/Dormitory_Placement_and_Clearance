"""Private in-app notifications delivered to one authenticated account."""

import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class NotificationCategory(models.TextChoices):
    GENERAL = "GENERAL", "General"
    PLACEMENT = "PLACEMENT", "Placement"
    TRANSFER = "TRANSFER", "Transfer"
    INVENTORY = "INVENTORY", "Inventory"
    CLEARANCE = "CLEARANCE", "Clearance"
    ADMINISTRATION = "ADMINISTRATION", "Administration"


class Notification(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="notifications",
    )
    category = models.CharField(
        max_length=20,
        choices=NotificationCategory.choices,
        default=NotificationCategory.GENERAL,
        db_index=True,
    )
    title = models.CharField(max_length=160)
    message = models.CharField(max_length=1000)
    target_path = models.CharField(max_length=300, blank=True)
    read_at = models.DateTimeField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "read_at", "created_at"])]

    def clean(self):
        if self.target_path and not self.target_path.startswith("/"):
            raise ValidationError({"target_path": "Notification links must be relative application paths."})
        if self.target_path.startswith("//"):
            raise ValidationError({"target_path": "External or protocol-relative notification links are not allowed."})

    def __str__(self) -> str:
        return f"{self.title} → {self.user.username}"
