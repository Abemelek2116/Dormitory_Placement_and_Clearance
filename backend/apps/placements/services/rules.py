"""Safe coordinator updates to placement rules."""

from django.db import IntegrityError, transaction

from apps.audit.services import record_audit
from apps.placements.models import AcademicYear, AssignmentStatus, BedAssignment, PlacementRule
from apps.placements.services.eligibility import build_placement_context, validate_specific_bed
from apps.placements.services.placement import PlacementOperationError


def update_placement_rules(*, academic_year_id, actor, batch_matching_enabled, department_matching_enabled):
    try:
        with transaction.atomic():
            academic_year = AcademicYear.objects.select_for_update().get(pk=academic_year_id)
            rule, _created = PlacementRule.objects.select_for_update().get_or_create(academic_year=academic_year)
            assignments = list(
                BedAssignment.objects.select_related(
                    "student__user", "student__official_record", "bed__room", "bed__room__block"
                ).filter(academic_year=academic_year, status=AssignmentStatus.ACTIVE)
            )
            beds = [assignment.bed for assignment in assignments]
            if beds:
                # Ensure related compatibility configuration is loaded for each physical bed.
                from apps.dormitories.models import Bed

                beds = list(
                    Bed.objects.filter(pk__in=[bed.pk for bed in beds])
                    .select_related("room", "room__block")
                    .prefetch_related(
                        "room__compatible_gender_categories",
                        "room__block__compatible_gender_categories",
                    )
                )
                bed_by_id = {str(bed.id): bed for bed in beds}
            else:
                bed_by_id = {}

            class ProposedRules:
                pass

            proposed = ProposedRules()
            proposed.batch_matching_enabled = batch_matching_enabled
            proposed.department_matching_enabled = department_matching_enabled
            if assignments:
                context = build_placement_context(beds=beds, academic_year=academic_year, for_update=True)
                for assignment in assignments:
                    context.active_student_ids.discard(str(assignment.student_id))
                    valid, code, message = validate_specific_bed(
                        student=assignment.student,
                        bed=bed_by_id[str(assignment.bed_id)],
                        context=context,
                        rules=proposed,
                        allow_occupied=True,
                    )
                    context.active_student_ids.add(str(assignment.student_id))
                    if not valid:
                        raise PlacementOperationError(
                            f"These rules would invalidate the active placement for {assignment.student.official_record.student_id}: {message}",
                            code=code or "ACTIVE_PLACEMENT_WOULD_BE_INVALID",
                            status_code=409,
                        )

            before = {
                "batch_matching_enabled": rule.batch_matching_enabled,
                "department_matching_enabled": rule.department_matching_enabled,
            }
            rule.batch_matching_enabled = batch_matching_enabled
            rule.department_matching_enabled = department_matching_enabled
            rule.updated_by = actor
            rule.save(update_fields=[
                "batch_matching_enabled", "department_matching_enabled", "updated_by", "updated_at"
            ])
            record_audit(
                actor=actor,
                action="placement.rules_updated",
                entity_type="PlacementRule",
                object_id=rule.id,
                metadata={
                    "academic_year": academic_year.name,
                    "before": before,
                    "after": {
                        "batch_matching_enabled": rule.batch_matching_enabled,
                        "department_matching_enabled": rule.department_matching_enabled,
                    },
                },
            )
            return rule
    except AcademicYear.DoesNotExist as exc:
        raise PlacementOperationError("The selected academic year does not exist.", code="ACADEMIC_YEAR_NOT_FOUND", status_code=404) from exc
    except IntegrityError as exc:
        raise PlacementOperationError("Placement rules could not be updated because another operation changed them.", code="RULE_UPDATE_CONFLICT", status_code=409) from exc
