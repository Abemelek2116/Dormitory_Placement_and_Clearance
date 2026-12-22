"""Shared dormitory query scoping and occupancy annotations."""

from django.db.models import Count, Q

from apps.accounts.models import UserRole
from apps.placements.models import AssignmentStatus

from apps.dormitories.models import Bed, DormitoryBlock, Room


def visible_blocks_for(user):
    """Return blocks visible to an authenticated user, scoped for block proctors."""
    queryset = DormitoryBlock.objects.all()
    if user.is_superuser or user.role in {UserRole.SYSTEM_ADMIN, UserRole.COORDINATOR}:
        return queryset
    if user.role == UserRole.PROCTOR:
        return queryset.filter(
            proctor_assignments__proctor=user,
            proctor_assignments__is_active=True,
            proctor_assignments__proctor__is_active=True,
        ).distinct()
    return queryset.none()


def annotate_block_occupancy(queryset=None):
    queryset = queryset if queryset is not None else DormitoryBlock.objects.all()
    return queryset.annotate(
        active_room_count=Count("rooms", filter=Q(rooms__is_active=True), distinct=True),
        active_bed_count=Count(
            "rooms__beds",
            filter=Q(rooms__is_active=True, rooms__beds__is_active=True),
            distinct=True,
        ),
        occupied_bed_count=Count(
            "rooms__beds__assignments",
            filter=Q(
                rooms__is_active=True,
                rooms__beds__is_active=True,
                rooms__beds__assignments__status=AssignmentStatus.ACTIVE,
            ),
            distinct=True,
        ),
    )


def annotate_room_occupancy(queryset=None):
    queryset = queryset if queryset is not None else Room.objects.all()
    return queryset.annotate(
        active_bed_count=Count("beds", filter=Q(beds__is_active=True), distinct=True),
        occupied_bed_count=Count(
            "beds__assignments",
            filter=Q(beds__is_active=True, beds__assignments__status=AssignmentStatus.ACTIVE),
            distinct=True,
        ),
    )


def annotate_bed_occupancy(queryset=None):
    queryset = queryset if queryset is not None else Bed.objects.all()
    return queryset.annotate(
        active_assignment_count=Count(
            "assignments",
            filter=Q(assignments__status=AssignmentStatus.ACTIVE),
            distinct=True,
        ),
    )


def block_ids_visible_to(user):
    return visible_blocks_for(user).values_list("id", flat=True)
