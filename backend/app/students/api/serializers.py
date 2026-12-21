from rest_framework import serializers

from apps.students.models import (
    OfficialStudentRecord,
    RegistrationRequest,
    RosterImportBatch,
    RosterImportRow,
    StudentProfile,
)


class StudentRegistrationSerializer(serializers.Serializer):
    student_id = serializers.CharField(max_length=50, trim_whitespace=True)
    full_name = serializers.CharField(max_length=200, trim_whitespace=True)
    gender = serializers.CharField(max_length=80, trim_whitespace=True)
    department = serializers.CharField(max_length=150, trim_whitespace=True)
    batch = serializers.CharField(max_length=80, trim_whitespace=True)
    password = serializers.CharField(write_only=True, trim_whitespace=False, min_length=8, max_length=128)
    confirm_password = serializers.CharField(write_only=True, trim_whitespace=False, min_length=8, max_length=128)

    def validate(self, attrs):
        if attrs["password"] != attrs["confirm_password"]:
            raise serializers.ValidationError({"confirm_password": "The passwords do not match."})
        return attrs


class RegistrationStatusSerializer(serializers.ModelSerializer):
    class Meta:
        model = RegistrationRequest
        fields = ("public_reference", "status", "submitted_at")


class OfficialStudentRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = OfficialStudentRecord
        fields = ("student_id", "full_name", "gender_value", "department_value", "batch_value")
        read_only_fields = fields


class StudentProfileSerializer(serializers.ModelSerializer):
    official_record = OfficialStudentRecordSerializer(read_only=True)

    class Meta:
        model = StudentProfile
        fields = ("id", "official_record", "phone_number", "created_at")
        read_only_fields = ("id", "official_record", "created_at")


class RosterImportRowSerializer(serializers.ModelSerializer):
    class Meta:
        model = RosterImportRow
        fields = ("row_number", "student_id", "normalized_data", "errors", "status")


class RosterImportBatchSerializer(serializers.ModelSerializer):
    uploaded_by_name = serializers.CharField(source="uploaded_by.username", read_only=True)

    class Meta:
        model = RosterImportBatch
        fields = (
            "id", "uploaded_by_name", "original_filename", "file_format", "status",
            "total_rows", "valid_rows", "rejected_rows", "imported_rows", "created_at", "committed_at",
        )
        read_only_fields = fields


class OfficialStudentRecordCorrectionSerializer(serializers.Serializer):
    """Controlled correction of authoritative roster fields by an administrator."""

    full_name = serializers.CharField(max_length=200, required=False, trim_whitespace=True)
    gender_value = serializers.CharField(max_length=80, required=False, trim_whitespace=True)
    department_value = serializers.CharField(max_length=150, required=False, trim_whitespace=True)
    batch_value = serializers.CharField(max_length=80, required=False, trim_whitespace=True)
    correction_reason = serializers.CharField(max_length=500, min_length=8, write_only=True)

    def validate(self, attrs):
        fields = {"full_name", "gender_value", "department_value", "batch_value"}
        if not fields.intersection(attrs):
            raise serializers.ValidationError("Provide at least one official roster field to correct.")
        for field in fields.intersection(attrs):
            if not attrs[field].strip():
                raise serializers.ValidationError({field: "This value cannot be empty."})
        return attrs
