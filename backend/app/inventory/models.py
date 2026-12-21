"""Configurable property catalog and append-only issue/return/damage records."""

import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower


class DamageType(models.TextChoices):
    DAMAGED = "DAMAGED", "Damaged"
    MISSING = "MISSING", "Missing"


class InventoryItem(models.Model):
    """A configurable type of property managed by the university."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=120)
    description = models.CharField(max_length=500, blank=True)
    must_return = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_inventory_items",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(Lower("name"), name="uniq_inventory_item_name_ci"),
            models.UniqueConstraint(Lower("code"), name="uniq_inventory_item_code_ci"),
        ]
        indexes = [models.Index(fields=["is_active", "name"])]

    def save(self, *args, **kwargs):
        if not self._state.adding and self.issues.exists():
            original = type(self).objects.filter(pk=self.pk).values("code", "name", "must_return").first()
            if original and any(original[field] != getattr(self, field) for field in ("code", "name", "must_return")):
                raise ValidationError(
                    "Item code, name and return policy cannot be changed after the item has been issued. Deactivate the item type and create a new one instead."
                )
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"


class IssuedItem(models.Model):
    """An immutable record of property issued against one placement."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    assignment = models.ForeignKey(
        "placements.BedAssignment",
        on_delete=models.PROTECT,
        related_name="issued_items",
    )
    item = models.ForeignKey(
        InventoryItem,
        on_delete=models.PROTECT,
        related_name="issues",
    )
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    must_return_at_issue = models.BooleanField(default=True)
    condition_at_issue = models.CharField(max_length=120)
    remarks = models.CharField(max_length=1000, blank=True)
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="issued_property_records",
    )
    issued_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-issued_at"]
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="issued_item_quantity_positive"),
        ]
        indexes = [models.Index(fields=["assignment", "issued_at"])]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            from django.core.exceptions import ValidationError

            raise ValidationError("Issue records are immutable; record a return or correction event instead.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        from django.core.exceptions import ValidationError

        raise ValidationError("Issued-property history cannot be deleted.")

    def __str__(self) -> str:
        return f"{self.item.name} × {self.quantity} — {self.assignment}"


class ItemReturn(models.Model):
    """An immutable return event; partial returns remain separately traceable."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    issued_item = models.ForeignKey(
        IssuedItem,
        on_delete=models.PROTECT,
        related_name="returns",
    )
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    condition_on_return = models.CharField(max_length=120)
    remarks = models.CharField(max_length=1000, blank=True)
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="received_property_returns",
    )
    returned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-returned_at"]
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="item_return_quantity_positive"),
        ]
        indexes = [models.Index(fields=["issued_item", "returned_at"])]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            from django.core.exceptions import ValidationError

            raise ValidationError("Return records are immutable; create a correcting event instead.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        from django.core.exceptions import ValidationError

        raise ValidationError("Property-return history cannot be deleted.")


class DamageRecord(models.Model):
    """An immutable damaged/missing property finding linked to an issue."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    issued_item = models.ForeignKey(
        IssuedItem,
        on_delete=models.PROTECT,
        related_name="damage_records",
    )
    damage_type = models.CharField(max_length=10, choices=DamageType.choices)
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    remarks = models.CharField(max_length=1500)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="recorded_property_damage",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="damage_record_quantity_positive"),
        ]
        indexes = [models.Index(fields=["issued_item", "damage_type", "created_at"]) ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            from django.core.exceptions import ValidationError

            raise ValidationError("Damage findings are immutable; add a new event to correct the record.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        from django.core.exceptions import ValidationError

        raise ValidationError("Damage and missing-property history cannot be deleted.")

    def __str__(self) -> str:
        return f"{self.get_damage_type_display()} — {self.issued_item.item.name}"
