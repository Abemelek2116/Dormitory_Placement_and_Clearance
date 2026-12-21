"""Validated API contracts for dormitory structure and compatibility settings."""

from rest_framework import serializers

from apps.accounts.models import User, UserRole
from apps.dormitories.models import (
    Bed,
    BlockProctorAssignment,
    DormitoryBlock,
    GenderCategory,
    RosterGenderMapping,
    Room,
)


def _active_student_category(student_profile):
    from apps.dormitories.models import RosterGenderMapping

    mapping = (
        RosterGenderMapping.objects.select_related("category")
        .filter(
            roster_value__iexact=student_profile.official_record.gender_value.strip(),
            is_active=True,
            category__is_active=True,
        )
        .first()
    )
    return mapping.category if mapping else None


def _ensure_active_placements_remain_compatible(assignments, allowed_block_ids, room_overrides=None):
    for assignment in assignments:
        category = _active_student_category(assignment.student)
        if category is None:
            raise serializers.ValidationError(
                "A gender mapping used by an active student placement is unresolved; compatibility cannot be changed safely."
            )
        effective_ids = set(allowed_block_ids)
        override_ids = (room_overrides or {}).get(assignment.bed.room_id)
        if override_ids is not None:
            effective_ids.intersection_update(override_ids)
        if category.id not in effective_ids:
            raise serializers.ValidationError(
                "This change would make an existing active student placement gender-incompatible. Transfer or clear the affected student first."
            )


def _ensure_active_placements_match_room_allocation_rules(assignments, batch_label, department_label):
    """Prevent room-label edits from invalidating active batch/department rules."""
    from apps.placements.services.eligibility import get_rules, normalized

    assignments = list(assignments)
    if not assignments:
        return

    academic_years = {
        assignment.academic_year_id: assignment.academic_year
        for assignment in assignments
    }
    rules_by_year = {
        year_id: get_rules(year, lock=True)
        for year_id, year in sorted(academic_years.items(), key=lambda item: str(item[0]))
    }
    proposed_batch = normalized(batch_label)
    proposed_department = normalized(department_label)

    for assignment in assignments:
        rules = rules_by_year[assignment.academic_year_id]
        record = assignment.student.official_record
        if rules.batch_matching_enabled and normalized(record.batch_value) != proposed_batch:
            raise serializers.ValidationError(
                {"batch_label": f"This change would invalidate the active placement for {record.student_id} under the enabled batch-matching rule."}
            )
        if rules.department_matching_enabled and normalized(record.department_value) != proposed_department:
            raise serializers.ValidationError(
                {"department_label": f"This change would invalidate the active placement for {record.student_id} under the enabled department-matching rule."}
            )


class GenderCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = GenderCategory
        fields = ("id", "code", "name", "description", "is_active", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_code(self, value):
        normalized = value.strip().lower()
        if not normalized:
            raise serializers.ValidationError("A category code is required.")
        return normalized

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("A category name is required.")
        return value

    def validate(self, attrs):
        if self.instance and attrs.get("is_active") is False and self.instance.is_active:
            from apps.placements.models import AssignmentStatus, BedAssignment

            from django.db.models import Q

            mapped_values = list(RosterGenderMapping.objects.filter(
                category=self.instance, is_active=True
            ).values_list("roster_value", flat=True))
            gender_filter = Q(pk__in=[])
            for roster_value in mapped_values:
                gender_filter |= Q(student__official_record__gender_value__iexact=roster_value)
            active_assignments = BedAssignment.objects.filter(
                status=AssignmentStatus.ACTIVE,
                bed__room__block__compatible_gender_categories=self.instance,
            ).filter(gender_filter).select_related("student__official_record", "bed__room")
            if active_assignments.exists():
                raise serializers.ValidationError({"is_active": "This category is used by active placements. Transfer or clear those students before deactivating it."})
        return attrs


class RosterGenderMappingSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)

    class Meta:
        model = RosterGenderMapping
        fields = (
            "id", "roster_value", "category", "category_name", "is_active", "created_by",
            "created_at", "updated_at",
        )
        read_only_fields = ("id", "created_by", "created_at", "updated_at")

    def validate_roster_value(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("A roster gender value cannot be empty.")
        return value

    def validate_category(self, value):
        if not value.is_active:
            raise serializers.ValidationError("Select an active gender category.")
        return value

    def validate(self, attrs):
        if self.instance:
            old_value = self.instance.roster_value
            old_category = self.instance.category
            new_value = attrs.get("roster_value", old_value)
            new_category = attrs.get("category", old_category)
            new_active = attrs.get("is_active", self.instance.is_active)
            if (new_value.casefold() != old_value.casefold() or new_category.pk != old_category.pk or not new_active):
                from apps.placements.models import AssignmentStatus, BedAssignment

                if BedAssignment.objects.filter(
                    status=AssignmentStatus.ACTIVE,
                    student__official_record__gender_value__iexact=old_value,
                ).exists():
                    raise serializers.ValidationError("This roster value is used by active placements. Transfer or clear those students before changing its mapping.")
        return attrs

    def create(self, validated_data):
        validated_data["created_by"] = self.context["request"].user
        return super().create(validated_data)


class DormitoryBlockSerializer(serializers.ModelSerializer):
    compatible_gender_categories = GenderCategorySerializer(many=True, read_only=True)
    compatible_gender_category_ids = serializers.PrimaryKeyRelatedField(
        source="compatible_gender_categories",
        many=True,
        queryset=GenderCategory.objects.filter(is_active=True),
        write_only=True,
        required=False,
    )
    room_count = serializers.IntegerField(source="active_room_count", read_only=True, default=0)
    bed_count = serializers.IntegerField(source="active_bed_count", read_only=True, default=0)
    occupied_beds = serializers.IntegerField(source="occupied_bed_count", read_only=True, default=0)
    available_beds = serializers.SerializerMethodField()

    class Meta:
        model = DormitoryBlock
        fields = (
            "id", "code", "name", "description", "compatible_gender_categories",
            "compatible_gender_category_ids", "is_active", "room_count", "bed_count",
            "occupied_beds", "available_beds", "created_at", "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def get_available_beds(self, obj):
        total = getattr(obj, "active_bed_count", 0)
        occupied = getattr(obj, "occupied_bed_count", 0)
        return max(total - occupied, 0)

    def validate_code(self, value):
        value = value.strip().upper()
        if not value:
            raise serializers.ValidationError("A block code is required.")
        return value

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("A block name is required.")
        return value

    def validate(self, attrs):
        instance = self.instance
        becoming_inactive = attrs.get("is_active") is False and instance and instance.is_active
        if instance:
            from apps.placements.models import AssignmentStatus

            proposed_code = attrs.get("code", instance.code)
            proposed_name = attrs.get("name", instance.name)
            has_assignment_history = instance.rooms.filter(beds__assignments__isnull=False).exists()
            if has_assignment_history and (proposed_code != instance.code or proposed_name != instance.name):
                raise serializers.ValidationError({"code": "Block identity cannot be changed after placement history exists."})
            selected_categories = attrs.get("compatible_gender_categories")
            if selected_categories is not None:
                proposed_ids = {category.id for category in selected_categories}
                active_assignments = instance.rooms.filter(
                    beds__assignments__status=AssignmentStatus.ACTIVE
                ).values_list("beds__assignments__id", flat=True)
                if active_assignments.exists():
                    from apps.placements.models import BedAssignment

                    assignments = BedAssignment.objects.filter(pk__in=active_assignments).select_related(
                        "student__official_record", "bed__room"
                    ).prefetch_related("bed__room__compatible_gender_categories")
                    room_overrides = {}
                    for room in instance.rooms.prefetch_related("compatible_gender_categories"):
                        has_override = room.compatible_gender_categories.exists()
                        room_overrides[room.id] = (
                            set(room.compatible_gender_categories.values_list("id", flat=True))
                            if has_override else None
                        )
                    _ensure_active_placements_remain_compatible(assignments, proposed_ids, room_overrides)
            if becoming_inactive:
                has_active_placements = instance.rooms.filter(
                    beds__assignments__status=AssignmentStatus.ACTIVE
                ).exists()
                has_active_proctors = instance.proctor_assignments.filter(is_active=True).exists()
                if has_active_placements:
                    raise serializers.ValidationError({"is_active": "A block with active student placements cannot be deactivated."})
                if has_active_proctors:
                    raise serializers.ValidationError({"is_active": "End active proctor assignments before deactivating this block."})
        return attrs


class RoomSerializer(serializers.ModelSerializer):
    block_code = serializers.CharField(source="block.code", read_only=True)
    compatible_gender_categories = GenderCategorySerializer(many=True, read_only=True)
    compatible_gender_category_ids = serializers.PrimaryKeyRelatedField(
        source="compatible_gender_categories",
        many=True,
        queryset=GenderCategory.objects.filter(is_active=True),
        write_only=True,
        required=False,
    )
    bed_count = serializers.IntegerField(source="active_bed_count", read_only=True, default=0)
    occupied_beds = serializers.IntegerField(source="occupied_bed_count", read_only=True, default=0)
    available_beds = serializers.SerializerMethodField()

    class Meta:
        model = Room
        fields = (
            "id", "block", "block_code", "room_number", "department_label", "batch_label",
            "compatible_gender_categories", "compatible_gender_category_ids", "description",
            "is_active", "bed_count", "occupied_beds", "available_beds", "created_at", "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def get_available_beds(self, obj):
        return max(getattr(obj, "active_bed_count", 0) - getattr(obj, "occupied_bed_count", 0), 0)

    def validate_room_number(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("A room number is required.")
        return value

    def validate(self, attrs):
        block = attrs.get("block", getattr(self.instance, "block", None))
        gender_compatibility_provided = "compatible_gender_categories" in attrs
        selected = attrs.get("compatible_gender_categories")
        if selected is None and self.instance:
            selected = list(self.instance.compatible_gender_categories.all())
        if selected and block:
            block_categories = set(block.compatible_gender_categories.values_list("id", flat=True))
            requested_ids = {category.id for category in selected}
            if not requested_ids.issubset(block_categories):
                raise serializers.ValidationError({
                    "compatible_gender_category_ids": "Room compatibility may narrow, but cannot broaden, its block's gender compatibility."
                })
        if self.instance:
            from apps.placements.models import AssignmentStatus, BedAssignment

            proposed_batch_label = attrs.get("batch_label", self.instance.batch_label)
            proposed_department_label = attrs.get("department_label", self.instance.department_label)
            if (
                proposed_batch_label != self.instance.batch_label
                or proposed_department_label != self.instance.department_label
            ):
                allocation_assignments = BedAssignment.objects.filter(
                    bed__room=self.instance,
                    status=AssignmentStatus.ACTIVE,
                ).select_related("student__official_record", "academic_year")
                _ensure_active_placements_match_room_allocation_rules(
                    allocation_assignments,
                    proposed_batch_label,
                    proposed_department_label,
                )

            if gender_compatibility_provided:
                selected_ids = {category.id for category in selected or []}
                block_ids = set(block.compatible_gender_categories.values_list("id", flat=True)) if block else set()
                override_ids = selected_ids if selected_ids else None
                active_assignments = BedAssignment.objects.filter(
                    bed__room=self.instance, status=AssignmentStatus.ACTIVE
                ).select_related("student__official_record", "bed__room")
                if active_assignments.exists():
                    _ensure_active_placements_remain_compatible(
                        active_assignments,
                        block_ids,
                        {self.instance.id: override_ids} if override_ids else {},
                    )

            proposed_room_number = attrs.get("room_number", self.instance.room_number)
            proposed_block = attrs.get("block", self.instance.block)
            has_bed_history = self.instance.beds.filter(assignments__isnull=False).exists()
            if has_bed_history and (proposed_room_number != self.instance.room_number or proposed_block.pk != self.instance.block_id):
                raise serializers.ValidationError({"room_number": "Room number and block cannot be changed after placement history exists."})
            if attrs.get("is_active") is False and self.instance.is_active:
                if self.instance.beds.filter(assignments__status=AssignmentStatus.ACTIVE).exists():
                    raise serializers.ValidationError({"is_active": "A room with active student placements cannot be deactivated."})
        if block and not block.is_active and (
            self.instance is None
            or "block" in attrs
            or attrs.get("is_active") is True
        ):
            raise serializers.ValidationError({"block": "Rooms can only be created or activated under active blocks."})
        return attrs


class BedSerializer(serializers.ModelSerializer):
    block_id = serializers.UUIDField(source="room.block_id", read_only=True)
    block_code = serializers.CharField(source="room.block.code", read_only=True)
    room_number = serializers.CharField(source="room.room_number", read_only=True)
    is_occupied = serializers.SerializerMethodField()
    active_assignment_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Bed
        fields = (
            "id", "room", "block_id", "block_code", "room_number", "bed_label", "description",
            "is_active", "is_occupied", "active_assignment_count", "created_at", "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def get_is_occupied(self, obj):
        return getattr(obj, "active_assignment_count", 0) > 0

    def validate_bed_label(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("A bed label is required.")
        return value

    def validate(self, attrs):
        room = attrs.get("room", getattr(self.instance, "room", None))
        if room and (self.instance is None or "room" in attrs or attrs.get("is_active") is True):
            if not room.is_active or not room.block.is_active:
                raise serializers.ValidationError({"room": "Beds can only be created or activated under an active room in an active block."})
        if self.instance:
            from apps.placements.models import AssignmentStatus

            has_assignment_history = self.instance.assignments.exists()
            proposed_bed_label = attrs.get("bed_label", self.instance.bed_label)
            proposed_room = attrs.get("room", self.instance.room)
            if has_assignment_history and (proposed_bed_label != self.instance.bed_label or proposed_room.pk != self.instance.room_id):
                raise serializers.ValidationError({"bed_label": "A bed's physical identity cannot be changed after placement history exists."})
            if attrs.get("is_active") is False and self.instance.is_active:
                if self.instance.assignments.filter(status=AssignmentStatus.ACTIVE).exists():
                    raise serializers.ValidationError({"is_active": "A bed with an active student assignment cannot be deactivated."})
        return attrs


class BlockProctorAssignmentSerializer(serializers.ModelSerializer):
    block_code = serializers.CharField(source="block.code", read_only=True)
    block_name = serializers.CharField(source="block.name", read_only=True)
    proctor_username = serializers.CharField(source="proctor.username", read_only=True)
    proctor_name = serializers.SerializerMethodField()
    assigned_by_name = serializers.CharField(source="assigned_by.username", read_only=True)

    class Meta:
        model = BlockProctorAssignment
        fields = (
            "id", "block", "block_code", "block_name", "proctor", "proctor_username",
            "proctor_name", "assigned_by_name", "assigned_at", "ended_at", "is_active", "notes",
        )
        read_only_fields = ("id", "assigned_by", "assigned_at", "ended_at", "is_active")

    def get_proctor_name(self, obj):
        return obj.proctor.get_full_name() or obj.proctor.username

    def validate(self, attrs):
        block = attrs.get("block")
        proctor = attrs.get("proctor")
        if block and not block.is_active:
            raise serializers.ValidationError({"block": "An inactive block cannot receive an assignment."})
        if proctor and (proctor.role != UserRole.PROCTOR or not proctor.is_active):
            raise serializers.ValidationError({"proctor": "Select an active Block Proctor account."})
        return attrs


class BlockProctorAssignmentCreateSerializer(serializers.Serializer):
    block = serializers.PrimaryKeyRelatedField(queryset=DormitoryBlock.objects.filter(is_active=True))
    proctor = serializers.PrimaryKeyRelatedField(queryset=User.objects.filter(role=UserRole.PROCTOR, is_active=True))
    notes = serializers.CharField(max_length=500, required=False, allow_blank=True, trim_whitespace=True)
