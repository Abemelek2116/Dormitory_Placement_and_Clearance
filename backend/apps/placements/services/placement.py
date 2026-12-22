"""Auditable preview, transactional automatic commit and manual placement services."""

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.audit.services import record_audit
from apps.dormitories.models import Bed
from apps.placements.models import (
    AcademicYear,
    AssignmentStatus,
    BedAssignment,
    PlacementResult,
    PlacementResultStatus,
    PlacementRun,
    PlacementRunStatus,
)
from apps.placements.services.eligibility import (
    assess_student,
    build_placement_context,
    get_rules,
    validate_specific_bed,
)
from apps.students.models import StudentProfile


class PlacementOperationError(Exception):
    def __init__(self, message: str, *, code: str = "PLACEMENT_INVALID", status_code: int = 400):
        super().__init__(message)
        self.code = code
        self.status_code = status_code


def configuration_snapshot(*, context, rules, students):
    """Capture all eligibility-affecting settings so stale previews cannot be committed."""
    bed_settings = []
    for bed in context.beds:
        bed_settings.append({
            "bed_id": str(bed.id),
            # These labels are the deterministic first-fit ordering keys. A change
            # after preview must invalidate the preview, even when eligibility
            # itself would remain unchanged.
            "block_code": bed.room.block.code.strip().casefold(),
            "room_number": bed.room.room_number.strip().casefold(),
            "bed_label": bed.bed_label.strip().casefold(),
            "effective_gender_category_ids": sorted(context.compatible_category_ids_by_bed.get(str(bed.id), set())),
            "batch_label": bed.room.batch_label.strip().casefold(),
            "department_label": bed.room.department_label.strip().casefold(),
        })
    return {
        "algorithm": "deterministic-first-fit-v1",
        "mandatory_gender_compatibility": True,
        "batch_matching_enabled": rules.batch_matching_enabled,
        "department_matching_enabled": rules.department_matching_enabled,
        "gender_mappings": sorted(
            [
                {"roster_value": key, "category_id": value}
                for key, value in context.gender_category_by_roster_value.items()
            ],
            key=lambda item: (item["roster_value"], item["category_id"]),
        ),
        "bed_eligibility_configuration": sorted(bed_settings, key=lambda item: item["bed_id"]),
        "student_eligibility_configuration": sorted(
            [
                {
                    "student_profile_id": str(student.id),
                    "official_student_id": student.official_record.student_id,
                    "full_name": student.official_record.full_name,
                    "gender_value": student.official_record.gender_value.strip().casefold(),
                    "batch_value": student.official_record.batch_value.strip().casefold(),
                    "department_value": student.official_record.department_value.strip().casefold(),
                    "user_is_active": student.user.is_active,
                    "user_role": student.user.role,
                }
                for student in students
            ],
            key=lambda item: (item["official_student_id"], item["student_profile_id"]),
        ),
    }


def create_placement_preview(*, academic_year_id, actor):
    try:
        academic_year = AcademicYear.objects.get(pk=academic_year_id)
    except AcademicYear.DoesNotExist as exc:
        raise PlacementOperationError("The selected academic year does not exist.", code="ACADEMIC_YEAR_NOT_FOUND", status_code=404) from exc
    if not academic_year.is_active:
        raise PlacementOperationError("Placement can only run for an active academic year.", code="ACADEMIC_YEAR_INACTIVE", status_code=409)

    rules = get_rules(academic_year)
    students = list(
        StudentProfile.objects.select_related("user", "official_record")
        .order_by("official_record__student_id")
    )
    context = build_placement_context(academic_year=academic_year)
    reserved_bed_ids: set[str] = set()
    preview_rows = []

    for student in students:
        bed, code, reason, outcome = assess_student(
            student=student,
            context=context,
            rules=rules,
            reserved_bed_ids=reserved_bed_ids,
        )
        if bed is not None:
            reserved_bed_ids.add(str(bed.id))
        preview_rows.append((student, bed, code, reason, outcome))

    try:
        with transaction.atomic():
            run = PlacementRun.objects.create(
                academic_year=academic_year,
                created_by=actor,
                status=PlacementRunStatus.PREVIEWED,
                rules_snapshot=configuration_snapshot(context=context, rules=rules, students=students),
                total_students=len(preview_rows),
                suggested_count=sum(1 for row in preview_rows if row[4] == "SUGGESTED"),
                unplaced_count=sum(1 for row in preview_rows if row[4] == "UNPLACED"),
                skipped_count=sum(1 for row in preview_rows if row[4] == "SKIPPED"),
            )
            PlacementResult.objects.bulk_create([
                PlacementResult(
                    run=run,
                    student=student,
                    suggested_bed=bed,
                    outcome=outcome,
                    reason_code=code,
                    reason=reason,
                )
                for student, bed, code, reason, outcome in preview_rows
            ], batch_size=500)
            record_audit(
                actor=actor,
                action="placement.preview_created",
                entity_type="PlacementRun",
                object_id=run.id,
                metadata={
                    "academic_year": academic_year.name,
                    "total_students": run.total_students,
                    "suggested_count": run.suggested_count,
                    "unplaced_count": run.unplaced_count,
                    "skipped_count": run.skipped_count,
                },
            )
            return run
    except IntegrityError as exc:
        raise PlacementOperationError("The placement preview could not be saved. Refresh and try again.", code="PREVIEW_SAVE_FAILED", status_code=409) from exc


def commit_placement_run(*, run_id, actor):
    try:
        with transaction.atomic():
            run = PlacementRun.objects.select_for_update().select_related("academic_year", "created_by").get(pk=run_id)
            if run.status != PlacementRunStatus.PREVIEWED:
                raise PlacementOperationError("Only a previewed placement run can be committed.", code="RUN_NOT_PREVIEWED", status_code=409)
            # Serialize every operation that can change active assignments or
            # placement rules on the academic-year row. Manual placement, transfers
            # and rule changes acquire this same lock before their other locks.
            academic_year = AcademicYear.objects.select_for_update().get(pk=run.academic_year_id)
            run.academic_year = academic_year
            if not academic_year.is_active:
                raise PlacementOperationError("The academic year is no longer active.", code="ACADEMIC_YEAR_INACTIVE", status_code=409)

            results = list(run.results.select_related("student__user", "student__official_record").order_by("student__official_record__student_id"))
            # Lock the current candidate population in a stable order. This also
            # locks joined user and official-roster rows so account/roster changes
            # cannot silently alter eligibility during the commit transaction.
            locked_students = {
                str(profile.id): profile
                for profile in StudentProfile.objects.select_for_update()
                .select_related("user", "official_record")
                .order_by("official_record__student_id", "id")
            }
            current_students = list(locked_students.values())

            locked_beds = list(
                Bed.objects.select_for_update()
                .filter(is_active=True, room__is_active=True, room__block__is_active=True)
                .select_related("room", "room__block")
                .prefetch_related(
                    "room__compatible_gender_categories",
                    "room__block__compatible_gender_categories",
                )
                .order_by("room__block__code", "room__room_number", "bed_label")
            )
            rules = get_rules(run.academic_year, lock=True)
            context = build_placement_context(beds=locked_beds, academic_year=run.academic_year, for_update=True)
            current_snapshot = configuration_snapshot(context=context, rules=rules, students=current_students)
            if current_snapshot != run.rules_snapshot:
                raise PlacementOperationError(
                    "Placement eligibility settings changed after this preview. Generate a new preview before committing.",
                    code="PLACEMENT_CONFIGURATION_CHANGED",
                    status_code=409,
                )

            reserved_bed_ids: set[str] = set()
            assigned_count = 0
            unplaced_count = 0
            skipped_count = 0
            now = timezone.now()

            for result in results:
                student = locked_students.get(str(result.student_id))
                if student is None:
                    result.outcome = PlacementResultStatus.SKIPPED
                    result.reason_code = "STUDENT_RECORD_UNAVAILABLE"
                    result.reason = "The student record is no longer available."
                    result.suggested_bed = None
                    result.save(update_fields=["outcome", "reason_code", "reason", "suggested_bed"])
                    skipped_count += 1
                    continue

                bed, code, reason, outcome = assess_student(
                    student=student,
                    context=context,
                    rules=rules,
                    reserved_bed_ids=reserved_bed_ids,
                )
                if bed is not None:
                    assignment = BedAssignment.objects.create(
                        student=student,
                        bed=bed,
                        academic_year=run.academic_year,
                        status=AssignmentStatus.ACTIVE,
                        assigned_by=actor,
                        remarks=f"Automatic placement run {run.id}",
                    )
                    context.occupied_bed_ids.add(str(bed.id))
                    context.active_student_ids.add(str(student.id))
                    reserved_bed_ids.add(str(bed.id))
                    result.suggested_bed = bed
                    result.bed_assignment = assignment
                    result.outcome = PlacementResultStatus.ASSIGNED
                    result.reason_code = "ASSIGNED"
                    result.reason = "Assigned successfully after commit-time eligibility and availability checks."
                    result.save(update_fields=["suggested_bed", "bed_assignment", "outcome", "reason_code", "reason"])
                    from apps.notifications.models import NotificationCategory
                    from apps.notifications.services import notify_user
                    notify_user(
                        user=student.user,
                        category=NotificationCategory.PLACEMENT,
                        title="Dormitory placement confirmed",
                        message=f"You have been assigned to {bed.room.block.code}, room {bed.room.room_number}, bed {bed.bed_label} for {run.academic_year.name}.",
                    )
                    record_audit(
                        actor=actor,
                        action="placement.student_assigned",
                        entity_type="BedAssignment",
                        object_id=assignment.id,
                        metadata={
                            "student_id": student.official_record.student_id,
                            "bed_id": str(bed.id),
                            "academic_year": run.academic_year.name,
                            "run_id": str(run.id),
                        },
                    )
                    assigned_count += 1
                else:
                    result.suggested_bed = None
                    result.bed_assignment = None
                    result.outcome = outcome
                    result.reason_code = code
                    result.reason = reason
                    result.save(update_fields=["suggested_bed", "bed_assignment", "outcome", "reason_code", "reason"])
                    if outcome == PlacementResultStatus.SKIPPED:
                        skipped_count += 1
                    else:
                        unplaced_count += 1

            run.status = PlacementRunStatus.COMMITTED
            run.assigned_count = assigned_count
            run.suggested_count = assigned_count
            run.unplaced_count = unplaced_count
            run.skipped_count = skipped_count
            run.committed_at = now
            run.save(update_fields=[
                "status", "assigned_count", "suggested_count", "unplaced_count", "skipped_count", "committed_at"
            ])
            record_audit(
                actor=actor,
                action="placement.run_committed",
                entity_type="PlacementRun",
                object_id=run.id,
                metadata={
                    "academic_year": run.academic_year.name,
                    "assigned_count": assigned_count,
                    "unplaced_count": unplaced_count,
                    "skipped_count": skipped_count,
                },
            )
            return run
    except PlacementRun.DoesNotExist as exc:
        raise PlacementOperationError("The placement run does not exist.", code="RUN_NOT_FOUND", status_code=404) from exc
    except IntegrityError as exc:
        raise PlacementOperationError(
            "A database integrity conflict prevented the placement run. No assignments from this transaction were committed.",
            code="PLACEMENT_INTEGRITY_CONFLICT",
            status_code=409,
        ) from exc


def create_manual_placement(*, student_id, bed_id, academic_year_id, actor, remarks=""):
    try:
        with transaction.atomic():
            academic_year = AcademicYear.objects.select_for_update().get(pk=academic_year_id)
            student = StudentProfile.objects.select_for_update().select_related("user", "official_record").get(pk=student_id)
            bed = Bed.objects.select_for_update().select_related("room", "room__block").prefetch_related(
                "room__compatible_gender_categories",
                "room__block__compatible_gender_categories",
            ).get(pk=bed_id)
            if not academic_year.is_active:
                raise PlacementOperationError("Placement can only be made in an active academic year.", code="ACADEMIC_YEAR_INACTIVE", status_code=409)
            rules = get_rules(academic_year, lock=True)
            context = build_placement_context(beds=[bed], academic_year=academic_year, for_update=True)
            valid, code, reason = validate_specific_bed(
                student=student,
                bed=bed,
                context=context,
                rules=rules,
            )
            if not valid:
                raise PlacementOperationError(reason, code=code, status_code=409)
            assignment = BedAssignment.objects.create(
                student=student,
                bed=bed,
                academic_year=academic_year,
                status=AssignmentStatus.ACTIVE,
                assigned_by=actor,
                remarks=remarks.strip() or "Authorized manual placement.",
            )
            from apps.notifications.models import NotificationCategory
            from apps.notifications.services import notify_user
            notify_user(
                user=student.user,
                category=NotificationCategory.PLACEMENT,
                title="Dormitory placement confirmed",
                message=f"You have been assigned to {bed.room.block.code}, room {bed.room.room_number}, bed {bed.bed_label} for {academic_year.name}.",
            )
            record_audit(
                actor=actor,
                action="placement.manual_assignment_created",
                entity_type="BedAssignment",
                object_id=assignment.id,
                metadata={
                    "student_id": student.official_record.student_id,
                    "bed_id": str(bed.id),
                    "academic_year": academic_year.name,
                    "remarks": assignment.remarks,
                },
            )
            return assignment
    except StudentProfile.DoesNotExist as exc:
        raise PlacementOperationError("The selected student does not exist.", code="STUDENT_NOT_FOUND", status_code=404) from exc
    except AcademicYear.DoesNotExist as exc:
        raise PlacementOperationError("The selected academic year does not exist.", code="ACADEMIC_YEAR_NOT_FOUND", status_code=404) from exc
    except Bed.DoesNotExist as exc:
        raise PlacementOperationError("The selected bed does not exist.", code="BED_NOT_FOUND", status_code=404) from exc
    except IntegrityError as exc:
        raise PlacementOperationError("The student or bed was assigned concurrently. Refresh and select an available bed.", code="PLACEMENT_INTEGRITY_CONFLICT", status_code=409) from exc
