"""Student transfer requests and atomic coordinator decisions."""

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.audit.services import record_audit
from apps.dormitories.models import Bed
from apps.placements.models import (
    AcademicYear,
    AssignmentStatus,
    BedAssignment,
    TransferRequest,
    TransferStatus,
)
from apps.placements.services.eligibility import (
    build_placement_context,
    get_rules,
    matching_beds_for_student,
    validate_specific_bed,
)
from apps.placements.services.placement import PlacementOperationError
from apps.students.models import StudentProfile


def get_transfer_options(*, student, academic_year):
    """Return only currently available beds satisfying the student's current rules."""
    if not academic_year.is_active:
        raise PlacementOperationError("Transfer options are only available for an active academic year.", code="ACADEMIC_YEAR_INACTIVE", status_code=409)
    current_assignment = BedAssignment.objects.filter(
        student=student,
        academic_year=academic_year,
        status=AssignmentStatus.ACTIVE,
    ).select_related("bed").first()
    if current_assignment is None:
        raise PlacementOperationError(
            "The student has no active placement for the selected academic year.",
            code="CURRENT_ASSIGNMENT_NOT_FOUND",
            status_code=409,
        )
    rules = get_rules(academic_year)
    context = build_placement_context(academic_year=academic_year)
    candidates, code, reason = matching_beds_for_student(
        student=student,
        context=context,
        rules=rules,
    )
    if not candidates:
        raise PlacementOperationError(reason, code=code, status_code=409)
    current_bed_id = str(current_assignment.bed_id)
    return [
        bed for bed in candidates
        if str(bed.id) != current_bed_id and str(bed.id) not in context.occupied_bed_ids
    ]


def create_transfer_request(*, student, academic_year_id, requested_bed_id, reason):
    try:
        with transaction.atomic():
            # Lock the year first, matching manual placement, automatic commit and
            # rule updates so these operations cannot cross a policy change.
            academic_year = AcademicYear.objects.select_for_update().get(pk=academic_year_id)
            locked_student = StudentProfile.objects.select_for_update().select_related(
                "user", "official_record"
            ).get(pk=student.pk)
            if not academic_year.is_active:
                raise PlacementOperationError("Transfers can only be requested for an active academic year.", code="ACADEMIC_YEAR_INACTIVE", status_code=409)
            current_assignment = BedAssignment.objects.select_for_update().filter(
                student=locked_student,
                academic_year=academic_year,
                status=AssignmentStatus.ACTIVE,
            ).select_related("bed").first()
            if current_assignment is None:
                raise PlacementOperationError("You do not have an active placement for this academic year.", code="CURRENT_ASSIGNMENT_NOT_FOUND", status_code=409)
            bed = Bed.objects.select_for_update().select_related(
                "room", "room__block"
            ).prefetch_related(
                "room__compatible_gender_categories",
                "room__block__compatible_gender_categories",
            ).get(pk=requested_bed_id)
            if bed.pk == current_assignment.bed_id:
                raise PlacementOperationError("Select a different destination bed.", code="SAME_DESTINATION_BED", status_code=400)
            rules = get_rules(academic_year, lock=True)
            context = build_placement_context(beds=[bed], academic_year=academic_year, for_update=True)
            # The student's existing placement is valid; it must not disqualify a transfer.
            context.active_student_ids.discard(str(locked_student.id))
            valid, code, message = validate_specific_bed(
                student=locked_student,
                bed=bed,
                context=context,
                rules=rules,
            )
            if not valid:
                raise PlacementOperationError(message, code=code, status_code=409)
            transfer = TransferRequest.objects.create(
                student=locked_student,
                academic_year=academic_year,
                current_assignment=current_assignment,
                requested_bed=bed,
                reason=reason.strip(),
                status=TransferStatus.PENDING,
            )
            from django.contrib.auth import get_user_model
            from apps.accounts.models import UserRole
            from apps.notifications.models import NotificationCategory
            from apps.notifications.services import notify_users
            User = get_user_model()
            notify_users(
                users=User.objects.filter(is_active=True, role__in=[UserRole.COORDINATOR, UserRole.SYSTEM_ADMIN]),
                category=NotificationCategory.TRANSFER,
                title="Room transfer request submitted",
                message=f"Student {locked_student.official_record.student_id} submitted a room transfer request for {academic_year.name}.",
            )
            record_audit(
                actor=locked_student.user,
                action="placement.transfer_requested",
                entity_type="TransferRequest",
                object_id=transfer.id,
                metadata={
                    "student_id": locked_student.official_record.student_id,
                    "academic_year": academic_year.name,
                    "current_bed_id": str(current_assignment.bed_id),
                    "requested_bed_id": str(bed.id),
                },
            )
            return transfer
    except StudentProfile.DoesNotExist as exc:
        raise PlacementOperationError("The student profile does not exist.", code="STUDENT_NOT_FOUND", status_code=404) from exc
    except AcademicYear.DoesNotExist as exc:
        raise PlacementOperationError("The academic year does not exist.", code="ACADEMIC_YEAR_NOT_FOUND", status_code=404) from exc
    except Bed.DoesNotExist as exc:
        raise PlacementOperationError("The requested bed does not exist.", code="BED_NOT_FOUND", status_code=404) from exc
    except IntegrityError as exc:
        raise PlacementOperationError("A pending transfer already exists or the requested bed changed. Refresh and try again.", code="TRANSFER_CONFLICT", status_code=409) from exc


def decide_transfer_request(*, transfer_id, actor, decision, decision_note=""):
    try:
        with transaction.atomic():
            # Resolve the immutable academic-year FK, lock that row, then lock the
            # request. This preserves a consistent year -> student -> bed -> rule
            # order with transfer submission and placement operations.
            year_id = TransferRequest.objects.only("academic_year_id").get(pk=transfer_id).academic_year_id
            academic_year = AcademicYear.objects.select_for_update().get(pk=year_id)
            transfer = TransferRequest.objects.select_for_update().select_related(
                "student__user", "student__official_record"
            ).get(pk=transfer_id)
            transfer.academic_year = academic_year
            if transfer.status != TransferStatus.PENDING:
                raise PlacementOperationError("Only a pending transfer request can receive a decision.", code="TRANSFER_ALREADY_DECIDED", status_code=409)
            now = timezone.now()

            if decision == "REJECT":
                transfer.status = TransferStatus.REJECTED
                transfer.decided_by = actor
                transfer.decided_at = now
                transfer.decision_note = decision_note.strip()
                transfer.save(update_fields=["status", "decided_by", "decided_at", "decision_note"])
                from apps.notifications.models import NotificationCategory
                from apps.notifications.services import notify_user
                notify_user(
                    user=transfer.student.user,
                    category=NotificationCategory.TRANSFER,
                    title="Room transfer request declined",
                    message=transfer.decision_note or "Your room transfer request was declined.",
                )
                record_audit(
                    actor=actor,
                    action="placement.transfer_rejected",
                    entity_type="TransferRequest",
                    object_id=transfer.id,
                    metadata={"student_id": transfer.student.official_record.student_id, "note": transfer.decision_note},
                )
                return transfer

            if decision != "APPROVE":
                raise PlacementOperationError("Choose APPROVE or REJECT.", code="INVALID_TRANSFER_DECISION", status_code=400)
            if not transfer.academic_year.is_active:
                raise PlacementOperationError("The academic year is no longer active.", code="ACADEMIC_YEAR_INACTIVE", status_code=409)

            student = StudentProfile.objects.select_for_update().select_related("user", "official_record").get(pk=transfer.student_id)
            if not student.user.is_active:
                raise PlacementOperationError("The student account is inactive; the transfer cannot be approved.", code="STUDENT_ACCOUNT_INACTIVE", status_code=409)

            bed_ids = sorted([str(transfer.current_assignment.bed_id), str(transfer.requested_bed_id)])
            locked_beds = list(
                Bed.objects.select_for_update()
                .filter(pk__in=bed_ids)
                .select_related("room", "room__block")
                .prefetch_related(
                    "room__compatible_gender_categories",
                    "room__block__compatible_gender_categories",
                )
                .order_by("id")
            )
            bed_by_id = {str(bed.id): bed for bed in locked_beds}
            current_bed = bed_by_id.get(str(transfer.current_assignment.bed_id))
            destination_bed = bed_by_id.get(str(transfer.requested_bed_id))
            if current_bed is None or destination_bed is None:
                raise PlacementOperationError("The current or requested bed no longer exists.", code="BED_NOT_FOUND", status_code=409)

            old_assignment = BedAssignment.objects.select_for_update().get(pk=transfer.current_assignment_id)
            if old_assignment.status != AssignmentStatus.ACTIVE:
                raise PlacementOperationError("The student's current assignment has changed. Refresh the request.", code="CURRENT_ASSIGNMENT_CHANGED", status_code=409)

            rules = get_rules(transfer.academic_year, lock=True)
            context = build_placement_context(beds=[destination_bed], academic_year=transfer.academic_year, for_update=True)
            context.active_student_ids.discard(str(student.id))
            valid, code, message = validate_specific_bed(
                student=student,
                bed=destination_bed,
                context=context,
                rules=rules,
            )
            if not valid:
                raise PlacementOperationError(message, code=code, status_code=409)

            old_assignment.status = AssignmentStatus.RELEASED
            old_assignment.released_at = now
            old_assignment.remarks = (old_assignment.remarks + " Transfer approved.").strip()
            old_assignment.save(update_fields=["status", "released_at", "remarks"])

            new_assignment = BedAssignment.objects.create(
                student=student,
                bed=destination_bed,
                academic_year=transfer.academic_year,
                status=AssignmentStatus.ACTIVE,
                assigned_by=actor,
                remarks=f"Approved transfer request {transfer.id}",
            )
            transfer.status = TransferStatus.APPROVED
            transfer.decided_by = actor
            transfer.decided_at = now
            transfer.decision_note = decision_note.strip()
            transfer.resulting_assignment = new_assignment
            transfer.save(update_fields=[
                "status", "decided_by", "decided_at", "decision_note", "resulting_assignment"
            ])
            from apps.notifications.models import NotificationCategory
            from apps.notifications.services import notify_user
            notify_user(
                user=student.user,
                category=NotificationCategory.TRANSFER,
                title="Room transfer approved",
                message=f"Your room transfer was approved. Your new bed is {destination_bed.room.block.code}, room {destination_bed.room.room_number}, bed {destination_bed.bed_label}.",
            )
            record_audit(
                actor=actor,
                action="placement.transfer_approved",
                entity_type="TransferRequest",
                object_id=transfer.id,
                metadata={
                    "student_id": student.official_record.student_id,
                    "old_assignment_id": str(old_assignment.id),
                    "new_assignment_id": str(new_assignment.id),
                    "old_bed_id": str(old_assignment.bed_id),
                    "new_bed_id": str(destination_bed.id),
                },
            )
            record_audit(
                actor=actor,
                action="placement.student_transferred",
                entity_type="BedAssignment",
                object_id=new_assignment.id,
                metadata={"student_id": student.official_record.student_id, "transfer_id": str(transfer.id)},
            )
            return transfer
    except TransferRequest.DoesNotExist as exc:
        raise PlacementOperationError("The transfer request does not exist.", code="TRANSFER_NOT_FOUND", status_code=404) from exc
    except AcademicYear.DoesNotExist as exc:
        raise PlacementOperationError("The academic year for this transfer no longer exists.", code="ACADEMIC_YEAR_NOT_FOUND", status_code=409) from exc
    except BedAssignment.DoesNotExist as exc:
        raise PlacementOperationError("The current assignment no longer exists.", code="CURRENT_ASSIGNMENT_NOT_FOUND", status_code=409) from exc
    except IntegrityError as exc:
        raise PlacementOperationError("A concurrent placement conflict prevented this transfer. The previous assignment has been preserved.", code="TRANSFER_INTEGRITY_CONFLICT", status_code=409) from exc
