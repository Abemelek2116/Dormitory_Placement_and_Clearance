"""Dormitory blocks, rooms, beds, compatibility configuration and proctor scope."""

import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower


class GenderCategory(models.Model):
    """A university-approved category used for dormitory compatibility matching."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.SlugField(max_length=40, unique=True)
    name = models.CharField(max_length=100, unique=True)
    description = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(Lower("name"), name="uniq_gender_category_name_ci"),
            models.UniqueConstraint(Lower("code"), name="uniq_gender_category_code_ci"),
        ]

    def __str__(self) -> str:
        return self.name


class RosterGenderMapping(models.Model):
    """Maps a literal value in an official roster to an approved category."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    roster_value = models.CharField(max_length=80)
    category = models.ForeignKey(
        GenderCategory,
        on_delete=models.PROTECT,
        related_name="roster_mappings",
    )
    is_active = models.BooleanField(default=True, db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_gender_mappings",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["roster_value"]
        constraints = [
            models.UniqueConstraint(
                Lower("roster_value"),
                name="uniq_roster_gender_mapping_value_ci",
            ),
        ]

    def clean(self):
        self.roster_value = self.roster_value.strip()
        if not self.roster_value:
            raise ValidationError({"roster_value": "A roster gender value is required."})
        if self.category_id and not self.category.is_active:
            raise ValidationError({"category": "Select an active gender category."})

    def __str__(self) -> str:
        return f"{self.roster_value} → {self.category.name}"


class DormitoryBlock(models.Model):
    """A physical dormitory block. Compatibility must be explicitly configured."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=30)
    name = models.CharField(max_length=120)
    description = models.CharField(max_length=500, blank=True)
    compatible_gender_categories = models.ManyToManyField(
        GenderCategory,
        blank=True,
        related_name="compatible_blocks",
    )
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(Lower("name"), name="uniq_dormitory_block_name_ci"),
            models.UniqueConstraint(Lower("code"), name="uniq_dormitory_block_code_ci"),
        ]
        indexes = [models.Index(fields=["is_active", "code"])]

    def clean(self):
        self.code = self.code.strip().upper()
        self.name = self.name.strip()
        if not self.code:
            raise ValidationError({"code": "A block code is required."})
        if not self.name:
            raise ValidationError({"name": "A block name is required."})

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"


class Room(models.Model):
    """A room within a block. Optional room gender categories narrow block policy."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    block = models.ForeignKey(
        DormitoryBlock,
        on_delete=models.PROTECT,
        related_name="rooms",
    )
    room_number = models.CharField(max_length=30)
    department_label = models.CharField(max_length=150, blank=True)
    batch_label = models.CharField(max_length=80, blank=True)
    compatible_gender_categories = models.ManyToManyField(
        GenderCategory,
        blank=True,
        related_name="compatible_rooms",
        help_text="Optional narrower compatibility. Empty means inherit the block's categories.",
    )
    description = models.CharField(max_length=500, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["block__code", "room_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["block", "room_number"],
                name="uniq_room_number_per_block",
            ),
        ]
        indexes = [models.Index(fields=["block", "is_active", "room_number"])]

    def clean(self):
        self.room_number = self.room_number.strip()
        self.department_label = self.department_label.strip()
        self.batch_label = self.batch_label.strip()
        if not self.room_number:
            raise ValidationError({"room_number": "A room number is required."})

    def __str__(self) -> str:
        return f"{self.block.code} / {self.room_number}"


class Bed(models.Model):
    """One physical bed. Availability is derived from active assignments, never stored."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    room = models.ForeignKey(Room, on_delete=models.PROTECT, related_name="beds")
    bed_label = models.CharField(max_length=30)
    description = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["room__block__code", "room__room_number", "bed_label"]
        constraints = [
            models.UniqueConstraint(
                fields=["room", "bed_label"],
                name="uniq_bed_label_per_room",
            ),
        ]
        indexes = [models.Index(fields=["room", "is_active", "bed_label"])]

    def clean(self):
        self.bed_label = self.bed_label.strip()
        if not self.bed_label:
            raise ValidationError({"bed_label": "A bed label is required."})

    @property
    def is_occupied(self) -> bool:
        """This property uses the assignment relation; occupancy is not a bed column."""
        if hasattr(self, "active_assignment_count"):
            return self.active_assignment_count > 0
        return self.assignments.filter(status="ACTIVE").exists()

    def __str__(self) -> str:
        return f"{self.room} / Bed {self.bed_label}"


class BlockProctorAssignment(models.Model):
    """Time-bounded assignment of a proctor to a block; history is retained."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    block = models.ForeignKey(
        DormitoryBlock,
        on_delete=models.PROTECT,
        related_name="proctor_assignments",
    )
    proctor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="block_assignments",
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_block_assignments",
    )
    assigned_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    notes = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-assigned_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["block", "proctor"],
                condition=models.Q(is_active=True),
                name="uniq_active_proctor_block_assignment",
            ),
        ]
        indexes = [
            models.Index(fields=["proctor", "is_active"]),
            models.Index(fields=["block", "is_active"]),
        ]

    def clean(self):
        from apps.accounts.models import UserRole

        if self.proctor_id and self.proctor.role != UserRole.PROCTOR:
            raise ValidationError({"proctor": "Only an account with the Block Proctor role can be assigned."})
        if self.proctor_id and not self.proctor.is_active:
            raise ValidationError({"proctor": "An inactive account cannot be assigned to a block."})
        if self.block_id and not self.block.is_active:
            raise ValidationError({"block": "An inactive block cannot receive a proctor assignment."})
        if not self.is_active and self.ended_at is None:
            raise ValidationError({"ended_at": "An ended assignment must have an end timestamp."})
        if self.is_active and self.ended_at is not None:
            raise ValidationError({"ended_at": "An active assignment cannot have an end timestamp."})

    def __str__(self) -> str:
        return f"{self.proctor.username} → {self.block.code}"
