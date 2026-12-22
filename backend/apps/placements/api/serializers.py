"""API representations for placement runs, assignments and transfers."""

from rest_framework import serializers

from apps.dormitories.models import Bed
from apps.students.models import StudentProfile
from apps.placements.models import (
    AcademicYear,
    BedAssignment,
    PlacementResult,
    PlacementRule,
    PlacementRun,
    TransferRequest,
)


class AcademicYearSerializer(serializers.ModelSerializer):
    class Meta:
        model = AcademicYear
        fields = ("id", "name", "start_date", "end_date", "is_active", "created_at")
        read_only_fields = ("id", "created_at")

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("An academic-year name is required.")
        return value

    def validate(self, attrs):
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if start and end and end < start:
            raise serializers.ValidationError({"end_date": "Academic-year end date cannot precede its start date."})
        return attrs


class PlacementRuleSerializer(serializers.ModelSerializer):
    academic_year_name = serializers.CharField(source="academic_year.name", read_only=True)
    updated_by_name = serializers.CharField(source="updated_by.username", read_only=True, allow_null=True)

    class Meta:
        model = PlacementRule
        fields = (
            "id", "academic_year", "academic_year_name", "batch_matching_enabled",
            "department_matching_enabled", "updated_by_name", "updated_at",
        )
        read_only_fields = ("id", "academic_year", "academic_year_name", "updated_by_name", "updated_at")


class PlacementPreviewCreateSerializer(serializers.Serializer):
    academic_year = serializers.PrimaryKeyRelatedField(queryset=AcademicYear.objects.filter(is_active=True))


class StudentPlacementSummarySerializer(serializers.Serializer):
    student_profile_id = serializers.UUIDField(source="id")
    student_id = serializers.CharField(source="official_record.student_id")
    full_name = serializers.CharField(source="official_record.full_name")
    department = serializers.CharField(source="official_record.department_value")
    batch = serializers.CharField(source="official_record.batch_value")


class BedSummarySerializer(serializers.ModelSerializer):
    block_code = serializers.CharField(source="room.block.code", read_only=True)
    block_name = serializers.CharField(source="room.block.name", read_only=True)
    room_number = serializers.CharField(source="room.room_number", read_only=True)
    display_label = serializers.SerializerMethodField()

    class Meta:
        model = Bed
        fields = ("id", "block_code", "block_name", "room_number", "bed_label", "display_label")

    def get_display_label(self, obj):
        return f"{obj.room.block.code} / {obj.room.room_number} / {obj.bed_label}"


class PlacementResultSerializer(serializers.ModelSerializer):
    student = StudentPlacementSummarySerializer(read_only=True)
    suggested_bed = BedSummarySerializer(read_only=True)
    bed_assignment_id = serializers.UUIDField(read_only=True, allow_null=True)

    class Meta:
        model = PlacementResult
        fields = ("id", "student", "suggested_bed", "bed_assignment_id", "outcome", "reason_code", "reason")


class PlacementRunSerializer(serializers.ModelSerializer):
    academic_year_name = serializers.CharField(source="academic_year.name", read_only=True)
    created_by_name = serializers.CharField(source="created_by.username", read_only=True)
    results = PlacementResultSerializer(many=True, read_only=True)

    class Meta:
        model = PlacementRun
        fields = (
            "id", "academic_year", "academic_year_name", "created_by_name", "status",
            "rules_snapshot", "total_students", "suggested_count", "assigned_count",
            "unplaced_count", "skipped_count", "created_at", "committed_at", "results",
        )




class PlacementRunSummarySerializer(serializers.ModelSerializer):
    academic_year_name = serializers.CharField(source="academic_year.name", read_only=True)
    created_by_name = serializers.CharField(source="created_by.username", read_only=True)

    class Meta:
        model = PlacementRun
        fields = (
            "id", "academic_year", "academic_year_name", "created_by_name", "status",
            "total_students", "suggested_count", "assigned_count",
            "unplaced_count", "skipped_count", "created_at", "committed_at",
        )


class EligibleStudentSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    student_id = serializers.CharField(source="official_record.student_id")
    full_name = serializers.CharField(source="official_record.full_name")
    gender_value = serializers.CharField(source="official_record.gender_value")
    department = serializers.CharField(source="official_record.department_value")
    batch = serializers.CharField(source="official_record.batch_value")


class ManualPlacementSerializer(serializers.Serializer):
    student = serializers.PrimaryKeyRelatedField(queryset=StudentProfile.objects.all())
    bed = serializers.PrimaryKeyRelatedField(queryset=Bed.objects.all())
    academic_year = serializers.PrimaryKeyRelatedField(queryset=AcademicYear.objects.filter(is_active=True))
    remarks = serializers.CharField(max_length=500, required=False, allow_blank=True, trim_whitespace=True)


class BedAssignmentSerializer(serializers.ModelSerializer):
    student_id = serializers.CharField(source="student.official_record.student_id", read_only=True)
    student_name = serializers.CharField(source="student.official_record.full_name", read_only=True)
    academic_year_name = serializers.CharField(source="academic_year.name", read_only=True)
    bed = BedSummarySerializer(read_only=True)
    assigned_by_name = serializers.CharField(source="assigned_by.username", read_only=True)

    class Meta:
        model = BedAssignment
        fields = (
            "id", "student_id", "student_name", "academic_year", "academic_year_name",
            "bed", "status", "assigned_by_name", "assigned_at", "released_at", "remarks",
        )


class TransferCreateSerializer(serializers.Serializer):
    academic_year = serializers.PrimaryKeyRelatedField(queryset=AcademicYear.objects.filter(is_active=True))
    requested_bed = serializers.PrimaryKeyRelatedField(queryset=Bed.objects.all())
    reason = serializers.CharField(max_length=1000, trim_whitespace=True)

    def validate_reason(self, value):
        if not value.strip():
            raise serializers.ValidationError("Explain why the transfer is being requested.")
        return value


class TransferDecisionSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=[("APPROVE", "Approve"), ("REJECT", "Reject")])
    decision_note = serializers.CharField(max_length=1000, required=False, allow_blank=True, trim_whitespace=True)

    def validate(self, attrs):
        if attrs["decision"] == "REJECT" and not attrs.get("decision_note", "").strip():
            raise serializers.ValidationError({"decision_note": "Provide a reason when rejecting a transfer."})
        return attrs


class TransferRequestSerializer(serializers.ModelSerializer):
    student_id = serializers.CharField(source="student.official_record.student_id", read_only=True)
    student_name = serializers.CharField(source="student.official_record.full_name", read_only=True)
    academic_year_name = serializers.CharField(source="academic_year.name", read_only=True)
    current_bed = BedSummarySerializer(source="current_assignment.bed", read_only=True)
    requested_bed = BedSummarySerializer(read_only=True)
    resulting_assignment_id = serializers.UUIDField(read_only=True, allow_null=True)
    decided_by_name = serializers.CharField(source="decided_by.username", read_only=True, allow_null=True)

    class Meta:
        model = TransferRequest
        fields = (
            "id", "student_id", "student_name", "academic_year", "academic_year_name",
            "current_bed", "requested_bed", "resulting_assignment_id", "reason", "status",
            "decision_note", "decided_by_name", "submitted_at", "decided_at",
        )

