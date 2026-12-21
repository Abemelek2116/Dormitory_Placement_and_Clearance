"""Transactional proctor-to-block assignment operations."""

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.accounts.models import User, UserRole
from apps.audit.services import record_audit

from apps.dormitories.models import BlockProctorAssignment, DormitoryBlock


class BlockAssignmentError(Exception):
    """A proctor assignment violates business rules."""


def assign_proctor(*, block_id, proctor_id, actor, notes=""):
    with transaction.atomic():
        block = get_object_or_404(DormitoryBlock.objects.select_for_update(), pk=block_id)
        proctor = get_object_or_404(User.objects.select_for_update(), pk=proctor_id)
        if not block.is_active:
            raise BlockAssignmentError("An inactive block cannot receive a proctor assignment.")
        if not proctor.is_active or proctor.role != UserRole.PROCTOR:
            raise BlockAssignmentError("Select an active account with the Block Proctor role.")
        existing = BlockProctorAssignment.objects.filter(
            block=block, proctor=proctor, is_active=True
        ).first()
        if existing:
            raise BlockAssignmentError("This proctor is already actively assigned to the selected block.")
        assignment = BlockProctorAssignment(
            block=block,
            proctor=proctor,
            assigned_by=actor,
            notes=notes.strip(),
        )
        try:
            assignment.full_clean()
            assignment.save()
        except (IntegrityError, ValidationError) as exc:
            raise BlockAssignmentError("The proctor assignment changed concurrently or violates an assignment rule. Refresh and try again.") from exc
        record_audit(
            actor=actor,
            action="dormitory.proctor_assigned",
            entity_type="BlockProctorAssignment",
            object_id=assignment.id,
            metadata={"block_id": str(block.id), "proctor_id": str(proctor.id)},
        )
        return assignment


def end_proctor_assignment(*, assignment_id, actor):
    with transaction.atomic():
        assignment = get_object_or_404(
            BlockProctorAssignment.objects.select_for_update().select_related("block", "proctor"),
            pk=assignment_id,
        )
        if not assignment.is_active:
            return assignment
        assignment.is_active = False
        assignment.ended_at = timezone.now()
        try:
            assignment.full_clean()
            assignment.save(update_fields=["is_active", "ended_at"])
        except (IntegrityError, ValidationError) as exc:
            raise BlockAssignmentError("The proctor assignment could not be ended.") from exc
        record_audit(
            actor=actor,
            action="dormitory.proctor_assignment_ended",
            entity_type="BlockProctorAssignment",
            object_id=assignment.id,
            metadata={"block_id": str(assignment.block_id), "proctor_id": str(assignment.proctor_id)},
        )
        return assignment
