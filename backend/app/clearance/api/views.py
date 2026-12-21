"""Role-scoped clearance, inspection, payment-verification and slip APIs."""

from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import UserRole
from apps.accounts.permissions import IsSystemAdministrator
from apps.audit.services import record_audit
from apps.dormitories.services.access import visible_blocks_for
from apps.placements.models import AcademicYear
from apps.students.models import StudentProfile

from apps.clearance.models import (
    ClearancePolicy,
    ClearanceRequest,
    ClearanceStatus,
    PaymentVerificationRecord,
)
from apps.clearance.services import (
    ClearanceOperationError,
    can_verify_payment,
    create_clearance_inspection,
    create_payment_verification,
    decide_clearance,
    get_clearance_policy,
    submit_clearance_request,
)
from .serializers import (
    ClearanceDecisionSerializer,
    ClearanceInspectionSerializer,
    ClearancePolicySerializer,
    ClearanceRequestSerializer,
    ClearanceSubmitSerializer,
    InspectionCreateSerializer,
    PaymentVerificationCreateSerializer,
    PaymentVerificationRecordSerializer,
)


def _operation_error(exc):
    payload = {"code": exc.code, "detail": str(exc)}
    if exc.blockers:
        payload["blockers"] = exc.blockers
    return Response(payload, status=exc.status_code)


def _paginate(request, queryset, serializer_class, view):
    paginator = PageNumberPagination()
    paginator.page_size = 25
    paginator.page_size_query_param = "page_size"
    paginator.max_page_size = 100
    page = paginator.paginate_queryset(queryset, request, view=view)
    return paginator.get_paginated_response(serializer_class(page, many=True, context={"request": request}).data)


def _clearance_queryset_for_user(user):
    queryset = ClearanceRequest.objects.select_related(
        "assignment__student__official_record",
        "assignment__academic_year",
        "assignment__bed__room__block",
        "decided_by",
    ).prefetch_related(
        "inspections", "payment_verifications__damage_records", "events",
    )
    if user.is_superuser or user.role in {UserRole.SYSTEM_ADMIN, UserRole.COORDINATOR}:
        return queryset
    if user.role == UserRole.PROCTOR:
        return queryset.filter(assignment__bed__room__block__in=visible_blocks_for(user))
    if user.role == UserRole.STUDENT:
        try:
            return queryset.filter(assignment__student=user.student_profile)
        except StudentProfile.DoesNotExist:
            return queryset.none()
    return queryset.none()


def _can_view_clearance(user, clearance):
    if user.is_superuser or user.role in {UserRole.SYSTEM_ADMIN, UserRole.COORDINATOR}:
        return True
    if user.role == UserRole.STUDENT:
        try:
            return clearance.assignment.student_id == user.student_profile.id
        except StudentProfile.DoesNotExist:
            return False
    if user.role == UserRole.PROCTOR:
        return visible_blocks_for(user).filter(pk=clearance.assignment.bed.room.block_id).exists()
    return False


class ClearanceRequestListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role not in {UserRole.SYSTEM_ADMIN, UserRole.COORDINATOR, UserRole.PROCTOR, UserRole.STUDENT} and not request.user.is_superuser:
            return Response({"detail": "Access denied."}, status=status.HTTP_403_FORBIDDEN)
        queryset = _clearance_queryset_for_user(request.user)
        clearance_status = request.query_params.get("status")
        if clearance_status in ClearanceStatus.values:
            queryset = queryset.filter(status=clearance_status)
        search = request.query_params.get("search", "").strip()
        if search:
            from django.db.models import Q

            queryset = queryset.filter(
                Q(assignment__student__official_record__student_id__icontains=search)
                | Q(assignment__student__official_record__full_name__icontains=search)
                | Q(assignment__bed__room__block__code__icontains=search)
                | Q(assignment__bed__room__room_number__icontains=search)
            )
        return _paginate(request, queryset, ClearanceRequestSerializer, self)

    def post(self, request):
        if request.user.role != UserRole.STUDENT:
            return Response({"detail": "Only students may submit their own clearance request."}, status=status.HTTP_403_FORBIDDEN)
        serializer = ClearanceSubmitSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            clearance = submit_clearance_request(
                student_user=request.user,
                academic_year_id=serializer.validated_data["academic_year"],
            )
        except ClearanceOperationError as exc:
            return _operation_error(exc)
        clearance = _clearance_queryset_for_user(request.user).get(pk=clearance.pk)
        return Response(ClearanceRequestSerializer(clearance, context={"request": request}).data, status=status.HTTP_201_CREATED)


class ClearanceRequestDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, clearance_id):
        clearance = get_object_or_404(_clearance_queryset_for_user(request.user), pk=clearance_id)
        if not _can_view_clearance(request.user, clearance):
            return Response({"detail": "Access denied."}, status=status.HTTP_403_FORBIDDEN)
        return Response(ClearanceRequestSerializer(clearance, context={"request": request}).data)


class ClearanceInspectionView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, clearance_id):
        if request.user.role != UserRole.PROCTOR:
            return Response({"detail": "Only the assigned block proctor may inspect property for clearance."}, status=status.HTTP_403_FORBIDDEN)
        serializer = InspectionCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            inspection = create_clearance_inspection(
                clearance_id=clearance_id,
                actor=request.user,
                inspection_complete=serializer.validated_data["inspection_complete"],
                condition_summary=serializer.validated_data.get("condition_summary", ""),
            )
        except ClearanceOperationError as exc:
            return _operation_error(exc)
        return Response(ClearanceInspectionSerializer(inspection).data, status=status.HTTP_201_CREATED)


class ClearanceDecisionView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, clearance_id):
        if request.user.role != UserRole.PROCTOR:
            return Response({"detail": "Only the assigned block proctor may make the final clearance decision."}, status=status.HTTP_403_FORBIDDEN)
        serializer = ClearanceDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            clearance = decide_clearance(
                clearance_id=clearance_id,
                actor=request.user,
                decision=serializer.validated_data["decision"],
                note=serializer.validated_data.get("note", ""),
            )
        except ClearanceOperationError as exc:
            return _operation_error(exc)
        clearance = _clearance_queryset_for_user(request.user).get(pk=clearance.pk)
        return Response(ClearanceRequestSerializer(clearance, context={"request": request}).data)


class PaymentVerificationListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not can_verify_payment(request.user):
            return Response({"detail": "Your account does not have receipt-verification permission."}, status=status.HTTP_403_FORBIDDEN)
        queryset = PaymentVerificationRecord.objects.select_related("clearance", "verifier").prefetch_related("damage_records")
        clearance_id = request.query_params.get("clearance")
        if clearance_id:
            queryset = queryset.filter(clearance_id=clearance_id)
        return _paginate(request, queryset, PaymentVerificationRecordSerializer, self)

    def post(self, request):
        if not can_verify_payment(request.user):
            return Response({"detail": "Your account does not have receipt-verification permission."}, status=status.HTTP_403_FORBIDDEN)
        serializer = PaymentVerificationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            verification = create_payment_verification(
                clearance_id=serializer.validated_data["clearance"],
                actor=request.user,
                receipt_reference=serializer.validated_data["receipt_reference"],
                outcome=serializer.validated_data["outcome"],
                damage_record_ids=serializer.validated_data["damage_record_ids"],
                remarks=serializer.validated_data.get("remarks", ""),
            )
        except ClearanceOperationError as exc:
            return _operation_error(exc)
        verification = PaymentVerificationRecord.objects.select_related("verifier").prefetch_related("damage_records").get(pk=verification.pk)
        return Response(PaymentVerificationRecordSerializer(verification).data, status=status.HTTP_201_CREATED)


class ClearancePolicyView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, academic_year_id):
        if request.user.role not in {UserRole.SYSTEM_ADMIN, UserRole.COORDINATOR, UserRole.PROCTOR} and not request.user.is_superuser:
            return Response({"detail": "Access denied."}, status=status.HTTP_403_FORBIDDEN)
        academic_year = get_object_or_404(AcademicYear, pk=academic_year_id)
        policy = get_clearance_policy(academic_year)
        return Response(ClearancePolicySerializer(policy).data)

    def patch(self, request, academic_year_id):
        if not (request.user.is_superuser or request.user.role == UserRole.SYSTEM_ADMIN):
            return Response({"detail": "Only a system administrator may configure clearance policy."}, status=status.HTTP_403_FORBIDDEN)
        academic_year = get_object_or_404(AcademicYear, pk=academic_year_id)
        with transaction.atomic():
            policy, _created = ClearancePolicy.objects.select_for_update().get_or_create(academic_year=academic_year)
            before = {
                "require_returnable_property_returned": policy.require_returnable_property_returned,
                "payment_verification_required_for_damage_or_missing": policy.payment_verification_required_for_damage_or_missing,
                "release_bed_on_approval": policy.release_bed_on_approval,
                "policy_notes": policy.policy_notes,
            }
            serializer = ClearancePolicySerializer(policy, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            policy = serializer.save(updated_by=request.user)
            after = {
                "require_returnable_property_returned": policy.require_returnable_property_returned,
                "payment_verification_required_for_damage_or_missing": policy.payment_verification_required_for_damage_or_missing,
                "release_bed_on_approval": policy.release_bed_on_approval,
                "policy_notes": policy.policy_notes,
            }
            record_audit(
                actor=request.user,
                action="clearance.policy_updated",
                entity_type="ClearancePolicy",
                object_id=policy.id,
                metadata={"academic_year": academic_year.name, "before": before, "after": after},
            )
        return Response(ClearancePolicySerializer(policy).data)


class ClearanceSlipView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, clearance_id):
        clearance = get_object_or_404(_clearance_queryset_for_user(request.user), pk=clearance_id)
        if not _can_view_clearance(request.user, clearance):
            return Response({"detail": "Access denied."}, status=status.HTTP_403_FORBIDDEN)
        if clearance.status != ClearanceStatus.APPROVED:
            return Response({"code": "CLEARANCE_NOT_APPROVED", "detail": "A clearance slip is available only after approval."}, status=status.HTTP_409_CONFLICT)
        assignment = clearance.assignment
        return Response({
            "reference": str(clearance.public_reference),
            "student_name": assignment.student.official_record.full_name,
            "student_id": assignment.student.official_record.student_id,
            "block_code": assignment.bed.room.block.code,
            "block_name": assignment.bed.room.block.name,
            "room_number": assignment.bed.room.room_number,
            "bed_label": assignment.bed.bed_label,
            "status": clearance.get_status_display(),
            "approved_by": clearance.decided_by.get_full_name() or clearance.decided_by.username,
            "approved_at": clearance.approved_at,
            "academic_year": assignment.academic_year.name,
        })
