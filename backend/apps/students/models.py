"""Authoritative roster, student profile and self-registration records."""

import uuid

from django.conf import settings
from django.db import models
from django.db.models.functions import Lower


class RosterImportStatus(models.TextChoices):
    PREVIEWED = "PREVIEWED", "Previewed"
    COMMITTED = "COMMITTED", "Committed"
    FAILED = "FAILED", "Failed"


class RosterRowStatus(models.TextChoices):
    VALID = "VALID", "Valid for import"
    INVALID = "INVALID", "Invalid data"
    DUPLICATE_IN_FILE = "DUPLICATE_IN_FILE", "Duplicate in uploaded file"
    ALREADY_EXISTS = "ALREADY_EXISTS", "Already exists in official roster"
    IMPORTED = "IMPORTED", "Imported"


class RegistrationStatus(models.TextChoices):
    PENDING_ACTIVATION = "PENDING_ACTIVATION", "Pending administrator activation"
    NEEDS_REVIEW = "NEEDS_REVIEW", "Needs administrator review"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"
    SUPERSEDED = "SUPERSEDED", "Superseded by a newer request"


class OfficialStudentRecord(models.Model):
    """One authoritative student entry imported from a university-approved roster."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    student_id = models.CharField(max_length=50, unique=True)
    full_name = models.CharField(max_length=200)
    gender_value = models.CharField(max_length=80)
    department_value = models.CharField(max_length=150)
    batch_value = models.CharField(max_length=80)
    import_batch = models.ForeignKey(
        "students.RosterImportBatch",
        on_delete=models.PROTECT,
        related_name="official_records",
    )
    source_row_number = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["student_id"]
        indexes = [
            models.Index(fields=["department_value", "batch_value"]),
            models.Index(fields=["gender_value"]),
        ]

    def __str__(self) -> str:
        return f"{self.student_id} — {self.full_name}"


class StudentProfile(models.Model):
    """Student account linked one-to-one to an authoritative imported record."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="student_profile",
    )
    official_record = models.OneToOneField(
        OfficialStudentRecord,
        on_delete=models.PROTECT,
        related_name="student_profile",
    )
    phone_number = models.CharField(max_length=30, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Student profile: {self.official_record.student_id}"


class RosterImportBatch(models.Model):
    """A previewable and auditable upload of an official student roster."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="roster_import_batches",
    )
    original_filename = models.CharField(max_length=255)
    file_sha256 = models.CharField(max_length=64, db_index=True)
    file_format = models.CharField(max_length=10)
    column_mapping = models.JSONField(default=dict, blank=True)
    status = models.CharField(
        max_length=12,
        choices=RosterImportStatus.choices,
        default=RosterImportStatus.PREVIEWED,
        db_index=True,
    )
    total_rows = models.PositiveIntegerField(default=0)
    valid_rows = models.PositiveIntegerField(default=0)
    rejected_rows = models.PositiveIntegerField(default=0)
    imported_rows = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    committed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "created_at"])]

    def __str__(self) -> str:
        return f"{self.original_filename} ({self.status})"


class RosterImportRow(models.Model):
    """Validated row-level preview; stores only the normalized roster columns."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    import_batch = models.ForeignKey(
        RosterImportBatch,
        on_delete=models.PROTECT,
        related_name="rows",
    )
    row_number = models.PositiveIntegerField()
    student_id = models.CharField(max_length=50, blank=True, db_index=True)
    normalized_data = models.JSONField(default=dict)
    errors = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=24, choices=RosterRowStatus.choices)
    official_record = models.ForeignKey(
        OfficialStudentRecord,
        on_delete=models.PROTECT,
        related_name="import_rows",
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ["row_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["import_batch", "row_number"],
                name="uniq_roster_batch_row_number",
            )
        ]
        indexes = [models.Index(fields=["import_batch", "status"])]

    def __str__(self) -> str:
        return f"Import row {self.row_number} ({self.status})"


class RegistrationRequest(models.Model):
    """Student self-registration attempt; never stores a submitted raw password."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    public_reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    student_id_submitted = models.CharField(max_length=50, db_index=True)
    full_name_submitted = models.CharField(max_length=200)
    gender_submitted = models.CharField(max_length=80)
    department_submitted = models.CharField(max_length=150)
    batch_submitted = models.CharField(max_length=80)
    official_record = models.ForeignKey(
        OfficialStudentRecord,
        on_delete=models.PROTECT,
        related_name="registration_requests",
        null=True,
        blank=True,
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="registration_requests",
        null=True,
        blank=True,
    )
    status = models.CharField(
        max_length=24,
        choices=RegistrationStatus.choices,
        default=RegistrationStatus.NEEDS_REVIEW,
        db_index=True,
    )
    internal_reason = models.CharField(max_length=255, blank=True)
    review_note = models.CharField(max_length=500, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="reviewed_registration_requests",
        null=True,
        blank=True,
    )
    submitted_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-submitted_at"]
        constraints = [
            models.UniqueConstraint(
                Lower("student_id_submitted"),
                condition=models.Q(
                    status__in=[
                        RegistrationStatus.PENDING_ACTIVATION,
                        RegistrationStatus.NEEDS_REVIEW,
                    ]
                ),
                name="uniq_open_registration_student_id_ci",
            )
        ]
        indexes = [models.Index(fields=["status", "submitted_at"])]

    def __str__(self) -> str:
        return f"{self.student_id_submitted} ({self.status})"
