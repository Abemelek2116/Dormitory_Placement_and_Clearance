"""Clearance API representations and validated action payloads."""

from rest_framework import serializers

from apps.clearance.models import (
    ClearanceEvent,
    ClearanceInspection,
    ClearancePolicy,
    ClearanceRequest,
    PaymentVerificationRecord,
)
from apps.inventory.models import DamageRecord
from apps.clearance.services import can_verify_payment


class ClearancePolicySerializer(serializers.ModelSerializer):
    academic_year_name = serializers.CharField(source="academic_year.name", read_only=True)
    updated_by_name = serializers.CharField(source="updated_by.username", read_only=True, allow_null=True)

    class Meta:
        model = ClearancePolicy
        fields = (
            "id", "academic_year", "academic_year_name", "require_returnable_property_returned",
            "payment_verification_required_for_damage_or_missing", "release_bed_on_approval",
            "policy_notes", "updated_by_name", "created_at", "updated_at",
        )
        read_only_fields = ("id", "academic_year", "academic_year_name", "updated_by_name", "created_at", "updated_at")


class ClearanceInspectionSerializer(serializers.ModelSerializer):
    inspector_name = serializers.CharField(source="inspector.get_full_name", read_only=True)

    class Meta:
        model = ClearanceInspection
        fields = (
            "id", "inspector_name", "inspection_complete", "condition_summary",
            "inventory_snapshot", "inspected_at",
        )
        read_only_fields = fields


class ClearanceEventSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.get_full_name", read_only=True)

    class Meta:
        model = ClearanceEvent
        fields = ("id", "actor_name", "event_type", "note", "created_at")
        read_only_fields = fields


class PaymentVerificationRecordSerializer(serializers.ModelSerializer):
    verifier_name = serializers.CharField(source="verifier.get_full_name", read_only=True)
    damage_record_ids = serializers.SerializerMethodField()

    class Meta:
        model = PaymentVerificationRecord
        fields = (
            "id", "receipt_reference", "outcome", "damage_record_ids", "verifier_name", "remarks", "verified_at",
        )
        read_only_fields = fields

    def get_damage_record_ids(self, obj):
        return [str(value) for value in obj.damage_records.values_list("id", flat=True)]


class ClearanceRequestSerializer(serializers.ModelSerializer):
    student_id = serializers.CharField(source="assignment.student.official_record.student_id", read_only=True)
    student_name = serializers.CharField(source="assignment.student.official_record.full_name", read_only=True)
    academic_year = serializers.CharField(source="assignment.academic_year.name", read_only=True)
    block_code = serializers.CharField(source="assignment.bed.room.block.code", read_only=True)
    block_name = serializers.CharField(source="assignment.bed.room.block.name", read_only=True)
    room_number = serializers.CharField(source="assignment.bed.room.room_number", read_only=True)
    bed_label = serializers.CharField(source="assignment.bed.bed_label", read_only=True)
    decided_by_name = serializers.CharField(source="decided_by.get_full_name", read_only=True, allow_null=True)
    latest_inspection = serializers.SerializerMethodField()
    payment_verifications = serializers.SerializerMethodField()
    events = ClearanceEventSerializer(many=True, read_only=True)

    class Meta:
        model = ClearanceRequest
        fields = (
            "id", "public_reference", "assignment", "student_id", "student_name", "academic_year",
            "block_code", "block_name", "room_number", "bed_label", "status", "hold_reason",
            "decision_note", "decided_by_name", "submitted_at", "decided_at", "approved_at",
            "latest_inspection", "payment_verifications", "events",
        )
        read_only_fields = fields

    def get_latest_inspection(self, obj):
        inspection = obj.inspections.order_by("-inspected_at").first()
        return ClearanceInspectionSerializer(inspection).data if inspection else None

    def get_payment_verifications(self, obj):
        request = self.context.get("request")
        if request is None or not can_verify_payment(request.user):
            return []
        return PaymentVerificationRecordSerializer(
            obj.payment_verifications.all(), many=True, context=self.context
        ).data


class ClearanceSubmitSerializer(serializers.Serializer):
    academic_year = serializers.UUIDField()


class InspectionCreateSerializer(serializers.Serializer):
    inspection_complete = serializers.BooleanField(default=False)
    condition_summary = serializers.CharField(max_length=1500, required=False, allow_blank=True, trim_whitespace=True)


class ClearanceDecisionSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=(("APPROVE", "Approve"), ("HOLD", "Hold")))
    note = serializers.CharField(max_length=1500, required=False, allow_blank=True, trim_whitespace=True)

    def validate(self, attrs):
        if attrs["decision"] == "HOLD" and not attrs.get("note", "").strip():
            raise serializers.ValidationError({"note": "A reason is required when placing clearance on hold."})
        return attrs


class PaymentVerificationCreateSerializer(serializers.Serializer):
    clearance = serializers.UUIDField()
    receipt_reference = serializers.CharField(max_length=120, trim_whitespace=True)
    outcome = serializers.ChoiceField(choices=(("VERIFIED", "Verified"), ("REJECTED", "Rejected")))
    damage_record_ids = serializers.ListField(
        child=serializers.UUIDField(),
        min_length=1,
        max_length=100,
    )
    remarks = serializers.CharField(max_length=1500, required=False, allow_blank=True, trim_whitespace=True)

    def validate_receipt_reference(self, value):
        if not value.strip():
            raise serializers.ValidationError("A receipt reference is required.")
        return value
