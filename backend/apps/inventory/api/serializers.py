"""Inventory API representations and input validation."""

from rest_framework import serializers

from apps.inventory.models import DamageRecord, InventoryItem, IssuedItem, ItemReturn


class InventoryItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = InventoryItem
        fields = ("id", "code", "name", "description", "must_return", "is_active", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_code(self, value):
        value = value.strip().upper()
        if not value:
            raise serializers.ValidationError("An item code is required.")
        return value

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("An item name is required.")
        return value


class IssuedItemSerializer(serializers.ModelSerializer):
    item = InventoryItemSerializer(read_only=True)
    student_id = serializers.CharField(source="assignment.student.official_record.student_id", read_only=True)
    student_name = serializers.CharField(source="assignment.student.official_record.full_name", read_only=True)
    academic_year = serializers.CharField(source="assignment.academic_year.name", read_only=True)
    block_code = serializers.CharField(source="assignment.bed.room.block.code", read_only=True)
    block_name = serializers.CharField(source="assignment.bed.room.block.name", read_only=True)
    room_number = serializers.CharField(source="assignment.bed.room.room_number", read_only=True)
    bed_label = serializers.CharField(source="assignment.bed.bed_label", read_only=True)
    returned_quantity = serializers.SerializerMethodField()
    outstanding_quantity = serializers.SerializerMethodField()

    class Meta:
        model = IssuedItem
        fields = (
            "id", "assignment", "student_id", "student_name", "academic_year", "block_code",
            "block_name", "room_number", "bed_label", "item", "quantity", "must_return_at_issue", "returned_quantity",
            "outstanding_quantity", "condition_at_issue", "remarks", "issued_by", "issued_at",
        )
        read_only_fields = fields

    def get_returned_quantity(self, obj):
        return sum(item.quantity for item in obj.returns.all())

    def get_outstanding_quantity(self, obj):
        return max(0, obj.quantity - self.get_returned_quantity(obj))


class IssueCreateSerializer(serializers.Serializer):
    assignment = serializers.UUIDField()
    item = serializers.PrimaryKeyRelatedField(queryset=InventoryItem.objects.filter(is_active=True))
    quantity = serializers.IntegerField(min_value=1, max_value=10000)
    condition_at_issue = serializers.CharField(max_length=120, trim_whitespace=True)
    remarks = serializers.CharField(max_length=1000, required=False, allow_blank=True, trim_whitespace=True)

    def validate_condition_at_issue(self, value):
        if not value.strip():
            raise serializers.ValidationError("Record the item's condition at issue.")
        return value


class ItemReturnSerializer(serializers.ModelSerializer):
    issued_item = serializers.UUIDField(source="issued_item_id", read_only=True)
    item_name = serializers.CharField(source="issued_item.item.name", read_only=True)
    assignment_id = serializers.UUIDField(source="issued_item.assignment_id", read_only=True)
    student_id = serializers.CharField(source="issued_item.assignment.student.official_record.student_id", read_only=True)
    received_by_name = serializers.CharField(source="received_by.username", read_only=True)

    class Meta:
        model = ItemReturn
        fields = (
            "id", "issued_item", "item_name", "student_id", "quantity", "condition_on_return",
            "remarks", "received_by_name", "returned_at",
        )
        read_only_fields = fields


class ReturnCreateSerializer(serializers.Serializer):
    issued_item = serializers.UUIDField()
    quantity = serializers.IntegerField(min_value=1, max_value=10000)
    condition_on_return = serializers.CharField(max_length=120, trim_whitespace=True)
    remarks = serializers.CharField(max_length=1000, required=False, allow_blank=True, trim_whitespace=True)

    def validate_condition_on_return(self, value):
        if not value.strip():
            raise serializers.ValidationError("Record the condition of the returned item.")
        return value


class DamageRecordSerializer(serializers.ModelSerializer):
    assignment_id = serializers.UUIDField(source="issued_item.assignment_id", read_only=True)
    item_name = serializers.CharField(source="issued_item.item.name", read_only=True)
    student_id = serializers.CharField(source="issued_item.assignment.student.official_record.student_id", read_only=True)
    block_code = serializers.CharField(source="issued_item.assignment.bed.room.block.code", read_only=True)
    recorded_by_name = serializers.CharField(source="recorded_by.username", read_only=True)

    class Meta:
        model = DamageRecord
        fields = (
            "id", "issued_item", "assignment_id", "item_name", "student_id", "block_code", "damage_type",
            "quantity", "remarks", "recorded_by_name", "created_at",
        )
        read_only_fields = fields


class DamageCreateSerializer(serializers.Serializer):
    issued_item = serializers.UUIDField()
    damage_type = serializers.ChoiceField(choices=("DAMAGED", "MISSING"))
    quantity = serializers.IntegerField(min_value=1, max_value=10000)
    remarks = serializers.CharField(max_length=1500, trim_whitespace=True)

    def validate_remarks(self, value):
        if not value.strip():
            raise serializers.ValidationError("An explanatory remark is required.")
        return value
