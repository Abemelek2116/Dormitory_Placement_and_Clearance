"""Fast, fail-closed placement eligibility evaluation shared by all workflows."""

from dataclasses import dataclass

from apps.accounts.models import UserRole
from apps.dormitories.models import Bed, GenderCategory, RosterGenderMapping
from apps.placements.models import AssignmentStatus, BedAssignment, PlacementRule


@dataclass
class PlacementContext:
    beds: list[Bed]
    gender_category_by_roster_value: dict[str, str]
    compatible_category_ids_by_bed: dict[str, set[str]]
    occupied_bed_ids: set[str]
    active_student_ids: set[str]


def normalized(value: str) -> str:
    return (value or "").strip().casefold()


def get_rules(academic_year, *, lock=False):
    rule, _created = PlacementRule.objects.get_or_create(academic_year=academic_year)
    if lock:
        return PlacementRule.objects.select_for_update().get(pk=rule.pk)
    return rule


def build_placement_context(*, beds=None, academic_year=None, for_update=False) -> PlacementContext:
    """Load eligibility and occupancy data; optionally lock mutable policy rows.

    Lock order is roster-gender mappings followed by categories. Mapping/category
    administration uses the same relative order, preventing eligibility changes
    from racing a critical placement transaction.
    """
    if beds is None:
        beds = list(
            Bed.objects.filter(
                is_active=True,
                room__is_active=True,
                room__block__is_active=True,
            )
            .select_related("room", "room__block")
            .prefetch_related(
                "room__compatible_gender_categories",
                "room__block__compatible_gender_categories",
            )
            .order_by("room__block__code", "room__room_number", "bed_label")
        )
    else:
        beds = list(beds)

    mapping_queryset = RosterGenderMapping.objects.filter(
        is_active=True,
        category__is_active=True,
    ).order_by("id")
    if for_update:
        mapping_queryset = mapping_queryset.select_for_update()
    mappings = list(mapping_queryset.values_list("roster_value", "category_id"))
    if for_update:
        # The mapping rows are locked first to match the mapping-edit endpoint;
        # category rows follow in stable primary-key order.
        list(
            GenderCategory.objects.select_for_update()
            .filter(is_active=True, pk__in=[category_id for _value, category_id in mappings])
            .order_by("id")
            .values_list("id", flat=True)
        )
    mapping_by_value = {normalized(value): str(category_id) for value, category_id in mappings}

    compatible_by_bed: dict[str, set[str]] = {}
    for bed in beds:
        block_categories = {
            str(category.id)
            for category in bed.room.block.compatible_gender_categories.all()
            if category.is_active
        }
        room_categories_all = list(bed.room.compatible_gender_categories.all())
        if room_categories_all:
            room_categories = {str(category.id) for category in room_categories_all if category.is_active}
            effective = block_categories.intersection(room_categories)
        else:
            effective = block_categories
        compatible_by_bed[str(bed.id)] = effective

    occupied_ids = set(
        str(value)
        for value in BedAssignment.objects.filter(status=AssignmentStatus.ACTIVE).values_list("bed_id", flat=True)
    )
    active_student_ids: set[str] = set()
    if academic_year is not None:
        active_student_ids = set(
            str(value)
            for value in BedAssignment.objects.filter(
                academic_year=academic_year,
                status=AssignmentStatus.ACTIVE,
            ).values_list("student_id", flat=True)
        )

    return PlacementContext(
        beds=beds,
        gender_category_by_roster_value=mapping_by_value,
        compatible_category_ids_by_bed=compatible_by_bed,
        occupied_bed_ids=occupied_ids,
        active_student_ids=active_student_ids,
    )


def matching_beds_for_student(*, student, context: PlacementContext, rules) -> tuple[list[Bed], str, str]:
    """Return beds satisfying mandatory gender and enabled optional matching rules."""
    if not student.user.is_active or student.user.role != UserRole.STUDENT:
        return [], "ACCOUNT_NOT_ACTIVE", "The student's account is not active."

    record = student.official_record
    category_id = context.gender_category_by_roster_value.get(normalized(record.gender_value))
    if not category_id:
        return [], "GENDER_MAPPING_UNRESOLVED", "The official roster gender value has no active approved mapping."

    gender_beds = [
        bed for bed in context.beds
        if category_id in context.compatible_category_ids_by_bed.get(str(bed.id), set())
    ]
    if not gender_beds:
        return [], "NO_GENDER_COMPATIBLE_BED", "No active bed is configured as compatible with the student's mapped gender category."

    candidates = gender_beds
    if rules.batch_matching_enabled:
        batch_value = normalized(record.batch_value)
        candidates = [
            bed for bed in candidates
            if batch_value and normalized(bed.room.batch_label)
            and normalized(bed.room.batch_label) == batch_value
        ]
        if not candidates:
            return [], "NO_BATCH_MATCHING_BED", "No gender-compatible bed satisfies the enabled batch matching rule, or the student's official batch is missing."

    if rules.department_matching_enabled:
        department_value = normalized(record.department_value)
        candidates = [
            bed for bed in candidates
            if department_value and normalized(bed.room.department_label)
            and normalized(bed.room.department_label) == department_value
        ]
        if not candidates:
            return [], "NO_DEPARTMENT_MATCHING_BED", "No bed satisfies the enabled department matching rule, or the student's official department is missing."

    return candidates, "", ""


def assess_student(*, student, context: PlacementContext, rules, reserved_bed_ids=None):
    """Return (bed, code, explanation, outcome) for one student."""
    student_id = str(student.id)
    if student_id in context.active_student_ids:
        return None, "ALREADY_PLACED", "The student already has an active placement in this academic year.", "SKIPPED"

    candidates, code, reason = matching_beds_for_student(
        student=student,
        context=context,
        rules=rules,
    )
    if not candidates:
        outcome = "SKIPPED" if code == "ACCOUNT_NOT_ACTIVE" else "UNPLACED"
        return None, code, reason, outcome

    reserved = reserved_bed_ids or set()
    for bed in candidates:
        bed_id = str(bed.id)
        if bed_id not in context.occupied_bed_ids and bed_id not in reserved:
            return bed, "", "A compatible active bed is available.", "SUGGESTED"

    return None, "NO_AVAILABLE_COMPATIBLE_BED", "Compatible beds exist, but all are occupied or already selected in this preview.", "UNPLACED"


def validate_specific_bed(*, student, bed, context: PlacementContext, rules, allow_occupied=False):
    """Validate one manually selected or requested destination bed."""
    if not bed.is_active or not bed.room.is_active or not bed.room.block.is_active:
        return False, "BED_INACTIVE", "The selected bed, room or block is inactive."
    if str(student.id) in context.active_student_ids:
        return False, "ALREADY_PLACED", "The student already has an active placement in this academic year."
    if not student.user.is_active or student.user.role != UserRole.STUDENT:
        return False, "ACCOUNT_NOT_ACTIVE", "The student's account is not active."

    candidates, code, reason = matching_beds_for_student(
        student=student,
        context=context,
        rules=rules,
    )
    if not candidates:
        return False, code, reason
    if str(bed.id) not in {str(item.id) for item in candidates}:
        return False, "BED_NOT_ELIGIBLE", "The selected bed does not satisfy the configured placement rules."
    if not allow_occupied and str(bed.id) in context.occupied_bed_ids:
        return False, "BED_NOT_AVAILABLE", "The selected bed is already occupied."
    return True, "", "The selected bed satisfies the configured placement rules."
