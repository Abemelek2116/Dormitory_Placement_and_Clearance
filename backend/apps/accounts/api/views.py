from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.models import Permission
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts.models import User, UserRole
from apps.accounts.permissions import IsSystemAdministrator
from apps.audit.services import record_audit
from .serializers import (
    LoginSerializer,
    PasswordChangeSerializer,
    StaffAccountCreateSerializer,
    StaffAccountUpdateSerializer,
    UserSummarySerializer,
)


class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    @method_decorator(csrf_protect)
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        submitted_username = serializer.validated_data["username"]
        matching_account = User.objects.filter(username__iexact=submitted_username).only("username").first()
        user = authenticate(
            request,
            username=matching_account.username if matching_account else submitted_username,
            password=serializer.validated_data["password"],
        )
        if user is None or not user.is_active:
            return Response(
                {"detail": "The supplied credentials are invalid or the account is not active."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        login(request, user)
        record_audit(actor=user, action="account.login", entity_type="User", object_id=user.id, metadata={"role": user.role})
        return Response({"user": UserSummarySerializer(user).data}, status=status.HTTP_200_OK)


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        actor = request.user
        record_audit(actor=actor, action="account.logout", entity_type="User", object_id=actor.id, metadata={"role": actor.role})
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class CurrentUserView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSummarySerializer(request.user).data)


class PasswordChangeView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_change"

    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if not request.user.check_password(serializer.validated_data["current_password"]):
            return Response({"detail": "The current password is incorrect."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            validate_password(serializer.validated_data["new_password"], user=request.user)
        except DjangoValidationError as exc:
            return Response({"new_password": list(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)
        request.user.set_password(serializer.validated_data["new_password"])
        request.user.save(update_fields=["password", "updated_at"])
        update_session_auth_hash(request, request.user)
        record_audit(actor=request.user, action="account.password_changed", entity_type="User", object_id=request.user.id, metadata={})
        return Response({"detail": "Your password was changed successfully."})


class StaffAccountListCreateView(APIView):
    permission_classes = [IsSystemAdministrator]

    def get(self, request):
        queryset = User.objects.exclude(role=UserRole.STUDENT).order_by("username")
        role = request.query_params.get("role")
        search = request.query_params.get("search", "").strip()
        if role in {choice for choice, _label in UserRole.choices if choice != UserRole.STUDENT}:
            queryset = queryset.filter(role=role)
        if search:
            queryset = queryset.filter(
                Q(username__icontains=search)
                | Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
            )
        return Response(UserSummarySerializer(queryset[:200], many=True).data)

    def post(self, request):
        serializer = StaffAccountCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        record_audit(actor=request.user, action="staff.account_created", entity_type="User", object_id=user.id, metadata={"role": user.role})
        return Response(UserSummarySerializer(user).data, status=status.HTTP_201_CREATED)


class StaffAccountDetailView(APIView):
    permission_classes = [IsSystemAdministrator]

    def get_object(self, pk):
        return get_object_or_404(User.objects.exclude(role=UserRole.STUDENT), pk=pk)

    def patch(self, request, pk):
        with transaction.atomic():
            user = get_object_or_404(
                User.objects.select_for_update().exclude(role=UserRole.STUDENT), pk=pk
            )
            if user.pk == request.user.pk:
                return Response({"detail": "Use a separate profile workflow to change your own account."}, status=status.HTTP_400_BAD_REQUEST)
            if user.is_superuser:
                return Response(
                    {"detail": "Superuser accounts cannot be changed through staff management."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            old_role = user.role
            serializer = StaffAccountUpdateSerializer(user, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            new_role = serializer.validated_data.get("role", user.role)
            new_active = serializer.validated_data.get("is_active", user.is_active)
            if old_role == UserRole.PROCTOR and (new_role != UserRole.PROCTOR or not new_active):
                from apps.dormitories.models import BlockProctorAssignment

                if BlockProctorAssignment.objects.filter(proctor=user, is_active=True).exists():
                    return Response(
                        {"detail": "End this proctor's active block assignments before changing their role or deactivating the account."},
                        status=status.HTTP_409_CONFLICT,
                    )
            if old_role == UserRole.SYSTEM_ADMIN and (new_role != UserRole.SYSTEM_ADMIN or not new_active):
                active_admins = User.objects.filter(role=UserRole.SYSTEM_ADMIN, is_active=True).count()
                if user.is_active and active_admins <= 1:
                    return Response({"detail": "The last active system administrator cannot be deactivated or demoted."}, status=status.HTTP_409_CONFLICT)
            serializer.save()
            record_audit(actor=request.user, action="staff.account_updated", entity_type="User", object_id=user.id, metadata={"old_role": old_role, "new_role": user.role})
        return Response(UserSummarySerializer(user).data)


    def post(self, request, pk):
        action = request.data.get("action")
        with transaction.atomic():
            user = get_object_or_404(
                User.objects.select_for_update().exclude(role=UserRole.STUDENT), pk=pk
            )
            if action == "set_payment_verification":
                if user.is_superuser:
                    return Response(
                        {"detail": "Superusers already have all permissions; their permissions cannot be toggled here."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                if "enabled" not in request.data or not isinstance(request.data.get("enabled"), bool):
                    return Response({"detail": "Provide enabled as true or false."}, status=status.HTTP_400_BAD_REQUEST)
                permission = get_object_or_404(
                    Permission,
                    codename="verify_payment",
                    content_type__app_label="clearance",
                    content_type__model="paymentverificationrecord",
                )
                was_enabled = user.user_permissions.filter(pk=permission.pk).exists()
                enabled = request.data["enabled"]
                if enabled:
                    user.user_permissions.add(permission)
                else:
                    user.user_permissions.remove(permission)
                if was_enabled != enabled:
                    record_audit(
                        actor=request.user,
                        action="staff.payment_verification_permission_changed",
                        entity_type="User",
                        object_id=user.id,
                        metadata={"enabled": enabled, "target_role": user.role},
                    )
                return Response(UserSummarySerializer(user).data)

            if action != "deactivate":
                return Response({"detail": "Unsupported account action."}, status=status.HTTP_400_BAD_REQUEST)
            if user.pk == request.user.pk or user.is_superuser:
                return Response(
                    {"detail": "You cannot deactivate your own account or a superuser."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if user.role == UserRole.PROCTOR:
                from apps.dormitories.models import BlockProctorAssignment

                if BlockProctorAssignment.objects.filter(proctor=user, is_active=True).exists():
                    return Response(
                        {"detail": "End this proctor's active block assignments before deactivating the account."},
                        status=status.HTTP_409_CONFLICT,
                    )
            if user.role == UserRole.SYSTEM_ADMIN and User.objects.filter(role=UserRole.SYSTEM_ADMIN, is_active=True).count() <= 1:
                return Response({"detail": "The last active system administrator cannot be deactivated."}, status=status.HTTP_409_CONFLICT)
            user.is_active = False
            user.save(update_fields=["is_active", "updated_at"])
            record_audit(actor=request.user, action="staff.account_deactivated", entity_type="User", object_id=user.id, metadata={"role": user.role})
        return Response(UserSummarySerializer(user).data)

