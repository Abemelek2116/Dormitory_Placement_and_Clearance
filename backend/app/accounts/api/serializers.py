from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from apps.accounts.models import User, UserRole


class UserSummarySerializer(serializers.ModelSerializer):
    display_name = serializers.SerializerMethodField()
    can_verify_payment = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ("id", "username", "first_name", "last_name", "email", "role", "display_name", "is_active", "is_superuser", "can_verify_payment")
        read_only_fields = fields

    def get_display_name(self, obj):
        return obj.get_full_name() or obj.username

    def get_can_verify_payment(self, obj):
        return bool(obj.is_active and (obj.is_superuser or obj.has_perm("clearance.verify_payment")))


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150, trim_whitespace=True)
    password = serializers.CharField(write_only=True, trim_whitespace=False, min_length=8, max_length=128, style={"input_type": "password"})


STAFF_ROLE_CHOICES = [
    (UserRole.SYSTEM_ADMIN, "System Administrator"),
    (UserRole.COORDINATOR, "Dormitory Coordinator"),
    (UserRole.PROCTOR, "Block Proctor"),
]


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False, min_length=8, max_length=128)
    confirm_password = serializers.CharField(write_only=True, trim_whitespace=False, min_length=8, max_length=128)

    def validate(self, attrs):
        if attrs["new_password"] != attrs["confirm_password"]:
            raise serializers.ValidationError({"confirm_password": "The new passwords do not match."})
        if attrs["new_password"] == attrs["current_password"]:
            raise serializers.ValidationError({"new_password": "Choose a password different from the current password."})
        return attrs


class StaffAccountCreateSerializer(serializers.ModelSerializer):
    role = serializers.ChoiceField(choices=STAFF_ROLE_CHOICES, required=True)
    password = serializers.CharField(write_only=True, trim_whitespace=False, min_length=8, max_length=128, style={"input_type": "password"})

    class Meta:
        model = User
        fields = ("id", "username", "first_name", "last_name", "email", "role", "password", "is_active")
        read_only_fields = ("id",)

    def validate_role(self, value):
        if value == UserRole.STUDENT:
            raise serializers.ValidationError("Student accounts must use the roster-based registration workflow.")
        return value

    def validate_password(self, value):
        validate_password(value)
        return value

    def create(self, validated_data):
        password = validated_data.pop("password")
        user = User(**validated_data)
        user.set_password(password)
        user.save()
        return user


class StaffAccountUpdateSerializer(serializers.ModelSerializer):
    role = serializers.ChoiceField(choices=STAFF_ROLE_CHOICES, required=False)

    class Meta:
        model = User
        fields = ("first_name", "last_name", "email", "role", "is_active")

    def validate_role(self, value):
        if value == UserRole.STUDENT:
            raise serializers.ValidationError("Staff accounts cannot be converted into student accounts.")
        return value
