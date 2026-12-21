"""Academic years, placement rules, auditable placement runs and room transfers."""

import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q


class AssignmentStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    RELEASED = "RELEASED", "Released"
    CANCELLED = "CANCELLED", "Cancelled"


class PlacementRunStatus(models.TextChoices):
    PREVIEWED = "PREVIEWED", "Previewed"
    COMMITTED = "COMMITTED", "Committed"
    FAILED = "FAILED", "Failed"


class PlacementResultStatus(models.TextChoices):
    SUGGESTED = "SUGGESTED", "Suggested bed"
    ASSIGNED = "ASSIGNED", "Assigned"
    UNPLACED = "UNPLACED", "Unplaced"
    SKIPPED = "SKIPPED", "Skipped"


class TransferStatus(models.TextChoices):
    PENDING = "PENDING", "Pending review"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"
    CANCELLED = "CANCELLED", "Cancelled"


class AcademicYear(models.Model):
    """A named university academic year; the institution supplies the convention."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=40, unique=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(start_date__isnull=True)
                | Q(end_date__isnull=True)
                | Q(end_date__gte=models.F("start_date")),
                name="academic_year_end_after_start",
            ),
        ]

    def clean(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError({"end_date": "Academic-year end date cannot precede its start date."})

    def __str__(self) -> str:
        return self.name


class PlacementRule(models.Model):
    """Coordinator-controlled optional matching rules for one academic year."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    academic_year = models.OneToOneField(
        AcademicYear,
        on_delete=models.PROTECT,
        related_name="placement_rule",
    )
    batch_matching_enabled = models.BooleanField(default=False)
    department_matching_enabled = models.BooleanField(default=False)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="updated_placement_rules",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["academic_year__name"]

    def __str__(self) -> str:
        return f"Placement rules — {self.academic_year.name}"


class BedAssignment(models.Model):
    """Current and historical relationship between a student and one physical bed."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    student = models.ForeignKey(
        "students.StudentProfile",
        on_delete=models.PROTECT,
        related_name="bed_assignments",
    )
    bed = models.ForeignKey(
        "dormitories.Bed",
        on_delete=models.PROTECT,
        related_name="assignments",
    )
    academic_year = models.ForeignKey(
        AcademicYear,
        on_delete=models.PROTECT,
        related_name="bed_assignments",
    )
    status = models.CharField(
        max_length=12,
        choices=AssignmentStatus.choices,
        default=AssignmentStatus.ACTIVE,
        db_index=True,
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_bed_assignments",
    )
    assigned_at = models.DateTimeField(auto_now_add=True)
    released_at = models.DateTimeField(null=True, blank=True)
    remarks = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-assigned_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["bed"],
                condition=Q(status=AssignmentStatus.ACTIVE),
                name="uniq_active_assignment_per_bed",
            ),
            models.UniqueConstraint(
                fields=["student", "academic_year"],
                condition=Q(status=AssignmentStatus.ACTIVE),
                name="uniq_active_student_academic_year",
            ),
            models.CheckConstraint(
                condition=(
                    Q(status=AssignmentStatus.ACTIVE, released_at__isnull=True)
                    | Q(
                        status__in=[AssignmentStatus.RELEASED, AssignmentStatus.CANCELLED],
                        released_at__isnull=False,
                    )
                ),
                name="assignment_release_timestamp_consistent",
            ),
        ]
        indexes = [
            models.Index(fields=["academic_year", "status"]),
            models.Index(fields=["student", "status"]),
            models.Index(fields=["bed", "status"]),
        ]

    def clean(self):
        if self.status == AssignmentStatus.ACTIVE and self.released_at is not None:
            raise ValidationError({"released_at": "An active assignment cannot have a release timestamp."})
        if self.status != AssignmentStatus.ACTIVE and self.released_at is None:
            raise ValidationError({"released_at": "A completed assignment must have a release timestamp."})

    def __str__(self) -> str:
        return f"{self.student.official_record.student_id} → {self.bed} ({self.academic_year})"


class PlacementRun(models.Model):
    """Persisted preview and commit history for an automatic placement operation."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    academic_year = models.ForeignKey(
        AcademicYear,
        on_delete=models.PROTECT,
        related_name="placement_runs",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="placement_runs",
    )
    status = models.CharField(
        max_length=12,
        choices=PlacementRunStatus.choices,
        default=PlacementRunStatus.PREVIEWED,
        db_index=True,
    )
    rules_snapshot = models.JSONField(default=dict, blank=True)
    total_students = models.PositiveIntegerField(default=0)
    suggested_count = models.PositiveIntegerField(default=0)
    assigned_count = models.PositiveIntegerField(default=0)
    unplaced_count = models.PositiveIntegerField(default=0)
    skipped_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    committed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["academic_year", "status", "created_at"])]

    def __str__(self) -> str:
        return f"Placement run {self.id} ({self.academic_year.name})"


class PlacementResult(models.Model):
    """One student's explainable outcome in a particular placement run."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    run = models.ForeignKey(PlacementRun, on_delete=models.PROTECT, related_name="results")
    student = models.ForeignKey(
        "students.StudentProfile",
        on_delete=models.PROTECT,
        related_name="placement_results",
    )
    suggested_bed = models.ForeignKey(
        "dormitories.Bed",
        on_delete=models.PROTECT,
        related_name="placement_suggestions",
        null=True,
        blank=True,
    )
    bed_assignment = models.OneToOneField(
        BedAssignment,
        on_delete=models.PROTECT,
        related_name="placement_result",
        null=True,
        blank=True,
    )
    outcome = models.CharField(max_length=12, choices=PlacementResultStatus.choices)
    reason_code = models.CharField(max_length=60, blank=True)
    reason = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["student__official_record__student_id"]
        constraints = [
            models.UniqueConstraint(fields=["run", "student"], name="uniq_placement_result_student_run"),
        ]
        indexes = [models.Index(fields=["run", "outcome"])]

    def clean(self):
        if self.outcome == PlacementResultStatus.ASSIGNED and self.bed_assignment_id is None:
            raise ValidationError({"bed_assignment": "An assigned result must reference its bed assignment."})
        if self.outcome != PlacementResultStatus.ASSIGNED and self.bed_assignment_id is not None:
            raise ValidationError({"bed_assignment": "Only an assigned result can reference a bed assignment."})


class TransferRequest(models.Model):
    """Student-requested transfer with preserved old and resulting assignment links."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    student = models.ForeignKey(
        "students.StudentProfile",
        on_delete=models.PROTECT,
        related_name="transfer_requests",
    )
    academic_year = models.ForeignKey(
        AcademicYear,
        on_delete=models.PROTECT,
        related_name="transfer_requests",
    )
    current_assignment = models.ForeignKey(
        BedAssignment,
        on_delete=models.PROTECT,
        related_name="transfer_requests_from",
    )
    requested_bed = models.ForeignKey(
        "dormitories.Bed",
        on_delete=models.PROTECT,
        related_name="transfer_requests_to",
    )
    resulting_assignment = models.ForeignKey(
        BedAssignment,
        on_delete=models.PROTECT,
        related_name="resulting_transfer_requests",
        null=True,
        blank=True,
    )
    reason = models.CharField(max_length=1000)
    status = models.CharField(
        max_length=12,
        choices=TransferStatus.choices,
        default=TransferStatus.PENDING,
        db_index=True,
    )
    decision_note = models.CharField(max_length=1000, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="decided_transfer_requests",
        null=True,
        blank=True,
    )
    submitted_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-submitted_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "academic_year"],
                condition=Q(status=TransferStatus.PENDING),
                name="uniq_pending_transfer_student_year",
            ),
        ]
        indexes = [
            models.Index(fields=["status", "submitted_at"]),
            models.Index(fields=["student", "academic_year", "status"]),
        ]

    def clean(self):
        if self.current_assignment_id and self.student_id:
            if self.current_assignment.student_id != self.student_id:
                raise ValidationError({"current_assignment": "The current assignment must belong to this student."})
            if self.current_assignment.academic_year_id != self.academic_year_id:
                raise ValidationError({"academic_year": "The transfer year must match the current assignment."})
        if self.current_assignment_id and self.requested_bed_id:
            if self.current_assignment.bed_id == self.requested_bed_id:
                raise ValidationError({"requested_bed": "Select a different destination bed."})
        if self.status == TransferStatus.PENDING and self.decided_at is not None:
            raise ValidationError({"decided_at": "A pending transfer cannot have a decision timestamp."})
        if self.status in {TransferStatus.APPROVED, TransferStatus.REJECTED} and self.decided_at is None:
            raise ValidationError({"decided_at": "A decided transfer must have a decision timestamp."})
        if self.status == TransferStatus.APPROVED and self.resulting_assignment_id is None:
            raise ValidationError({"resulting_assignment": "An approved transfer must reference its resulting assignment."})

    def __str__(self) -> str:
        return f"Transfer {self.student.official_record.student_id} ({self.status})"
