"""Fail-closed gender mapping and physical-space compatibility helpers."""

from apps.dormitories.models import GenderCategory, RosterGenderMapping


def resolve_roster_gender_category(roster_value: str) -> GenderCategory | None:
    """Resolve an exact roster label using the administrator-maintained mapping."""
    normalized = (roster_value or "").strip()
    if not normalized:
        return None
    mapping = (
        RosterGenderMapping.objects.select_related("category")
        .filter(roster_value__iexact=normalized, is_active=True, category__is_active=True)
        .first()
    )
    return mapping.category if mapping else None


def compatible_category_ids_for_bed(bed) -> set:
    """Return block categories narrowed by optional room-level categories.

    An empty block category set means no bed in the block is placement-compatible.
    A room override can only narrow the block's configured categories.
    """
    if not bed.is_active or not bed.room.is_active or not bed.room.block.is_active:
        return set()
    block_ids = set(bed.room.block.compatible_gender_categories.filter(is_active=True).values_list("id", flat=True))
    if not block_ids:
        return set()
    has_room_override = bed.room.compatible_gender_categories.exists()
    if not has_room_override:
        return block_ids
    room_ids = set(bed.room.compatible_gender_categories.filter(is_active=True).values_list("id", flat=True))
    # A configured override whose categories are all inactive remains restrictive;
    # it must not silently fall back to the broader block policy.
    return block_ids.intersection(room_ids)


def check_bed_gender_compatibility(*, bed, roster_gender_value: str) -> tuple[bool, str]:
    """Return an explainable eligibility result; unmapped values always fail closed."""
    if not bed.is_active:
        return False, "The bed is inactive."
    if not bed.room.is_active or not bed.room.block.is_active:
        return False, "The room or dormitory block is inactive."
    category = resolve_roster_gender_category(roster_gender_value)
    if category is None:
        return False, "The student's official roster gender value has no active university-approved mapping."
    if category.id not in compatible_category_ids_for_bed(bed):
        return False, "The bed is not configured as compatible with the student's mapped gender category."
    return True, "The bed is configured as compatible with the student's mapped gender category."
