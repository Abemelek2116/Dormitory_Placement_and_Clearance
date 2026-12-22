"""Policy, inspection, receipt verification and auditable clearance decisions."""

import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class ClearanceStatus(models.TextChoices):
    SUBMITTED = "SUBMITTED", "Submitted"
    ON_HOLD = "ON_HOLD", "On hold"
    APPROVED = "APPROVED", "Approved"


class PaymentVerificationOutcome(models.TextChoices):
    VERIFIED = "VERIFIED", "Verified"
    REJECTED = "REJECTED", "Rejected"


class ClearanceEventType(models.TextChoices):
    SUBMITTED = "SUBMITTED", "Submitted"
    RESUBMITTED = "RESUBMITTED", "Resubmitted"
    INSPECTED = "INSPECTED", "Property inspection recorded"
    PAYMENT_VERIFIED = "PAYMENT_VERIFIED", "Payment verified"
    PAYMENT_REJECTED = "PAYMENT_REJECTED", "Payment rejected"
    PLACED_ON_HOLD = "PLACED_ON_HOLD", "Placed on hold"
    APPROVED = "APPROVED", "Approved"


class ClearancePolicy(models.Model):
    """University-configurable rules; null means the university has not confirmed a policy."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    academic_year = models.OneToOneField(
        "placements.AcademicYear",
        on_delete=models.PROTECT,
        related_name="clearance_policy",
    )
    require_returnable_property_returned = models.BooleanField(default=True)
    payment_verification_required_for_damage_or_missing = models.BooleanField(
        null=True,
        blank=True,
        default=None,
        help_text="Null means the university has not confirmed whether damage/missing cases require receipt verification.",
    )
    release_bed_on_approval = models.BooleanField(
        null=True,
        blank=True,
        default=None,
        help_text="Null means the university has not confirmed whether approval releases the physical bed.",
    )
    policy_notes = models.CharField(max_length=1500, blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="updated_clearance_policies",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-academic_year__created_at"]

    def __str__(self) -> str:
        return f"Clearance policy — {self.academic_year.name}"


class ClearanceRequest(models.Model):
    """One traceable clearance case for a student's academic-year placement."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    public_reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    assignment = models.OneToOneField(
        "placements.BedAssignment",
        on_delete=models.PROTECT,
        related_name="clearance_request",
    )
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="submitted_clearance_requests",
    )
    status = models.CharField(
        max_length=12,
        choices=ClearanceStatus.choices,
        default=ClearanceStatus.SUBMITTED,
        db_index=True,
    )
    hold_reason = models.CharField(max_length=1500, blank=True)
    decision_note = models.CharField(max_length=1500, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="decided_clearance_requests",
        null=True,
        blank=True,
    )
    submitted_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-submitted_at"]
        indexes = [models.Index(fields=["status", "submitted_at"])]

    def clean(self):
        if self.status == ClearanceStatus.APPROVED and (self.decided_at is None or self.approved_at is None):
            raise ValidationError("An approved clearance requires a decision and approval timestamp.")
        if self.status == ClearanceStatus.ON_HOLD and not self.hold_reason.strip():
            raise ValidationError({"hold_reason": "A hold reason is required."})

    def __str__(self) -> str:
        return f"Clearance {self.public_reference} — {self.status}"


class ClearanceInspection(models.Model):
    """A proctor's recorded inspection of the inventory for a clearance case."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    clearance = models.ForeignKey(
        ClearanceRequest,
        on_delete=models.PROTECT,
        related_name="inspections",
    )
    inspector = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="clearance_inspections",
    )
    inspection_complete = models.BooleanField(default=False)
    condition_summary = models.CharField(max_length=1500, blank=True)
    inventory_snapshot = models.JSONField(default=list, blank=True)
    inspected_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-inspected_at"]
        indexes = [models.Index(fields=["clearance", "inspected_at"])]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Inspection records are immutable; create a new inspection instead.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Inspection history cannot be deleted.")


class PaymentVerificationRecord(models.Model):
    """A separate authorized staff decision about a receipt reference."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    clearance = models.ForeignKey(
        ClearanceRequest,
        on_delete=models.PROTECT,
        related_name="payment_verifications",
    )
    receipt_reference = models.CharField(max_length=120)
    outcome = models.CharField(max_length=10, choices=PaymentVerificationOutcome.choices)
    damage_records = models.ManyToManyField(
        "inventory.DamageRecord",
        blank=True,
        related_name="payment_verifications",
    )
    verifier = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="payment_verification_records",
    )
    remarks = models.CharField(max_length=1500, blank=True)
    verified_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-verified_at"]
        permissions = [
            ("verify_payment", "Can verify receipt references for dormitory clearance"),
        ]
        indexes = [models.Index(fields=["clearance", "outcome", "verified_at"])]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Payment verification records are immutable; create a new verification event.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Payment verification history cannot be deleted.")

    def __str__(self) -> str:
        return f"{self.receipt_reference} — {self.outcome}"


class ClearanceEvent(models.Model):
    """Append-only history of submission, inspection, payment and final decisions."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    clearance = models.ForeignKey(
        ClearanceRequest,
        on_delete=models.PROTECT,
        related_name="events",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="clearance_events",
    )
    event_type = models.CharField(max_length=24, choices=ClearanceEventType.choices)
    note = models.CharField(max_length=1500, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["clearance", "created_at"])]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Clearance events are append-only and cannot be edited.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Clearance event history cannot be deleted.")

    def __str__(self) -> str:
        return f"{self.event_type} — {self.clearance.public_reference}"
