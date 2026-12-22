"""Role-scoped API views for automatic/manual placement and room transfers."""

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import UserRole
from apps.audit.services import record_audit
from apps.dormitories.services.access import visible_blocks_for
from apps.placements.models import (
    AcademicYear,
    AssignmentStatus,
    BedAssignment,
    PlacementRun,
    TransferRequest,
    TransferStatus,
)
from apps.placements.services.eligibility import build_placement_context, get_rules, matching_beds_for_student
from apps.placements.services.placement import (
    PlacementOperationError,
    commit_placement_run,
    create_manual_placement,
    create_placement_preview,
)
from apps.placements.services.rules import update_placement_rules
from apps.placements.services.transfers import (
    create_transfer_request,
    decide_transfer_request,
    get_transfer_options,
)
from apps.students.models import StudentProfile

from .serializers import (
    AcademicYearSerializer,
    BedAssignmentSerializer,
    BedSummarySerializer,
    EligibleStudentSerializer,
    ManualPlacementSerializer,
    PlacementPreviewCreateSerializer,
    PlacementRuleSerializer,
    PlacementRunSummarySerializer,
    PlacementResultSerializer,
    TransferCreateSerializer,
    TransferDecisionSerializer,
    TransferRequestSerializer,
)


def _is_admin(user):
    return bool(user.is_authenticated and user.is_active and (user.is_superuser or user.role == UserRole.SYSTEM_ADMIN))


def _is_coordinator(user):
    return bool(user.is_authenticated and user.is_active and (user.is_superuser or user.role == UserRole.COORDINATOR))


def _is_admin_or_coordinator(user):
    return bool(user.is_authenticated and user.is_active and (user.is_superuser or user.role in {UserRole.SYSTEM_ADMIN, UserRole.COORDINATOR}))


def _operation_error(exc):
    return Response(
        {"code": exc.code, "detail": str(exc)},
        status=exc.status_code,
    )


def _paginate(request, queryset, serializer_class, view, page_size=25):
    paginator = PageNumberPagination()
    paginator.page_size = page_size
    paginator.page_size_query_param = "page_size"
    paginator.max_page_size = 100
    page = paginator.paginate_queryset(queryset, request, view=view)
    return paginator.get_paginated_response(serializer_class(page, many=True).data)


class AcademicYearListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        can_read_years = _is_admin_or_coordinator(request.user) or request.user.role == UserRole.PROCTOR
        if not can_read_years:
            return Response({"detail": "Only dormitory staff may view academic-year labels."}, status=status.HTTP_403_FORBIDDEN)
        queryset = AcademicYear.objects.all()
        return _paginate(request, queryset, AcademicYearSerializer, self)

    def post(self, request):
        if not _is_admin(request.user):
            return Response({"detail": "Only a system administrator may create academic years."}, status=status.HTTP_403_FORBIDDEN)
        serializer = AcademicYearSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                academic_year = serializer.save()
                record_audit(
                    actor=request.user,
                    action="placement.academic_year_created",
                    entity_type="AcademicYear",
                    object_id=academic_year.id,
                    metadata={"name": academic_year.name},
                )
        except IntegrityError:
            return Response(
                {"code": "ACADEMIC_YEAR_EXISTS", "detail": "An academic year with this name already exists."},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(AcademicYearSerializer(academic_year).data, status=status.HTTP_201_CREATED)


class PlacementRuleView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, academic_year_id):
        if not _is_admin_or_coordinator(request.user):
            return Response({"detail": "Access denied."}, status=status.HTTP_403_FORBIDDEN)
        academic_year = get_object_or_404(AcademicYear, pk=academic_year_id)
        rule = get_rules(academic_year)
        return Response(PlacementRuleSerializer(rule).data)

    def patch(self, request, academic_year_id):
        if not _is_coordinator(request.user):
            return Response({"detail": "Only the coordinator may configure placement rules."}, status=status.HTTP_403_FORBIDDEN)
        academic_year = get_object_or_404(AcademicYear, pk=academic_year_id)
        current = get_rules(academic_year)
        serializer = PlacementRuleSerializer(current, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            rule = update_placement_rules(
                academic_year_id=academic_year.id,
                actor=request.user,
                batch_matching_enabled=serializer.validated_data.get("batch_matching_enabled", current.batch_matching_enabled),
                department_matching_enabled=serializer.validated_data.get("department_matching_enabled", current.department_matching_enabled),
            )
        except PlacementOperationError as exc:
            return _operation_error(exc)
        return Response(PlacementRuleSerializer(rule).data)


class EligibleStudentsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not _is_admin_or_coordinator(request.user):
            return Response({"detail": "Only administrators and coordinators may view placement candidates."}, status=status.HTTP_403_FORBIDDEN)
        academic_year_id = request.query_params.get("academic_year")
        if not academic_year_id:
            return Response({"detail": "academic_year is required."}, status=status.HTTP_400_BAD_REQUEST)
        academic_year = get_object_or_404(AcademicYear, pk=academic_year_id)
        active_student_ids = BedAssignment.objects.filter(
            academic_year=academic_year,
            status=AssignmentStatus.ACTIVE,
        ).values("student_id")
        queryset = StudentProfile.objects.select_related("official_record", "user").filter(
            user__is_active=True,
            user__role=UserRole.STUDENT,
        ).exclude(pk__in=active_student_ids).order_by("official_record__student_id")
        search = request.query_params.get("search", "").strip()
        if search:
            queryset = queryset.filter(
                Q(official_record__student_id__icontains=search)
                | Q(official_record__full_name__icontains=search)
                | Q(official_record__department_value__icontains=search)
            )
        return _paginate(request, queryset, EligibleStudentSerializer, self, page_size=50)


class PlacementEligibleBedsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not _is_admin_or_coordinator(request.user):
            return Response({"detail": "Only administrators and coordinators may retrieve placement bed options."}, status=status.HTTP_403_FORBIDDEN)
        student_id = request.query_params.get("student")
        academic_year_id = request.query_params.get("academic_year")
        if not student_id or not academic_year_id:
            return Response({"detail": "student and academic_year are required."}, status=status.HTTP_400_BAD_REQUEST)
        student = get_object_or_404(StudentProfile.objects.select_related("user", "official_record"), pk=student_id)
        academic_year = get_object_or_404(AcademicYear, pk=academic_year_id)
        if not academic_year.is_active:
            return Response(
                {"code": "ACADEMIC_YEAR_INACTIVE", "detail": "Placement options are only available for an active academic year."},
                status=status.HTTP_409_CONFLICT,
            )
        if BedAssignment.objects.filter(student=student, academic_year=academic_year, status=AssignmentStatus.ACTIVE).exists():
            return Response({"detail": "The student already has an active placement for this academic year."}, status=status.HTTP_409_CONFLICT)
        rules = get_rules(academic_year)
        context = build_placement_context(academic_year=academic_year)
        candidates, _code, _reason = matching_beds_for_student(student=student, context=context, rules=rules)
        available = [bed for bed in candidates if str(bed.id) not in context.occupied_bed_ids]
        return Response(BedSummarySerializer(available, many=True).data)


class PlacementPreviewView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if not _is_coordinator(request.user):
            return Response({"detail": "Only the coordinator may generate placement previews."}, status=status.HTTP_403_FORBIDDEN)
        serializer = PlacementPreviewCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            run = create_placement_preview(
                academic_year_id=serializer.validated_data["academic_year"].id,
                actor=request.user,
            )
        except PlacementOperationError as exc:
            return _operation_error(exc)
        run = PlacementRun.objects.select_related("academic_year", "created_by").get(pk=run.pk)
        return Response(PlacementRunSummarySerializer(run).data, status=status.HTTP_201_CREATED)


class PlacementRunListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not _is_admin_or_coordinator(request.user):
            return Response({"detail": "Access denied."}, status=status.HTTP_403_FORBIDDEN)
        queryset = PlacementRun.objects.select_related("academic_year", "created_by")
        academic_year_id = request.query_params.get("academic_year")
        if academic_year_id:
            queryset = queryset.filter(academic_year_id=academic_year_id)
        return _paginate(request, queryset, PlacementRunSummarySerializer, self)


class PlacementRunDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, run_id):
        if not _is_admin_or_coordinator(request.user):
            return Response({"detail": "Access denied."}, status=status.HTTP_403_FORBIDDEN)
        run = get_object_or_404(
            PlacementRun.objects.select_related("academic_year", "created_by"),
            pk=run_id,
        )
        return Response(PlacementRunSummarySerializer(run).data)


class PlacementRunResultsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, run_id):
        if not _is_admin_or_coordinator(request.user):
            return Response({"detail": "Access denied."}, status=status.HTTP_403_FORBIDDEN)
        run = get_object_or_404(PlacementRun, pk=run_id)
        queryset = run.results.select_related(
            "student__official_record", "suggested_bed__room__block"
        ).order_by("student__official_record__student_id")
        outcome = request.query_params.get("outcome", "").upper()
        if outcome in {"SUGGESTED", "ASSIGNED", "UNPLACED", "SKIPPED"}:
            queryset = queryset.filter(outcome=outcome)
        search = request.query_params.get("search", "").strip()
        if search:
            queryset = queryset.filter(
                Q(student__official_record__student_id__icontains=search)
                | Q(student__official_record__full_name__icontains=search)
                | Q(reason__icontains=search)
                | Q(reason_code__icontains=search)
            )
        return _paginate(request, queryset, PlacementResultSerializer, self, page_size=50)


class PlacementRunCommitView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, run_id):
        if not _is_coordinator(request.user):
            return Response({"detail": "Only the coordinator may commit a placement run."}, status=status.HTTP_403_FORBIDDEN)
        try:
            run = commit_placement_run(run_id=run_id, actor=request.user)
        except PlacementOperationError as exc:
            return _operation_error(exc)
        run = PlacementRun.objects.select_related("academic_year", "created_by").get(pk=run.pk)
        return Response(PlacementRunSummarySerializer(run).data)


class ManualPlacementView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if not _is_coordinator(request.user):
            return Response({"detail": "Only the coordinator may make manual placements."}, status=status.HTTP_403_FORBIDDEN)
        serializer = ManualPlacementSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            assignment = create_manual_placement(
                student_id=serializer.validated_data["student"].id,
                bed_id=serializer.validated_data["bed"].id,
                academic_year_id=serializer.validated_data["academic_year"].id,
                actor=request.user,
                remarks=serializer.validated_data.get("remarks", ""),
            )
        except PlacementOperationError as exc:
            return _operation_error(exc)
        assignment = BedAssignment.objects.select_related(
            "student__official_record", "academic_year", "bed__room__block", "assigned_by"
        ).get(pk=assignment.pk)
        return Response(BedAssignmentSerializer(assignment).data, status=status.HTTP_201_CREATED)


class AssignmentListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        if not (user.is_superuser or user.role in {UserRole.SYSTEM_ADMIN, UserRole.COORDINATOR, UserRole.PROCTOR}):
            return Response({"detail": "Access denied."}, status=status.HTTP_403_FORBIDDEN)
        queryset = BedAssignment.objects.select_related(
            "student__official_record", "academic_year", "bed__room__block", "assigned_by"
        )
        if user.role == UserRole.PROCTOR and not user.is_superuser:
            queryset = queryset.filter(bed__room__block__in=visible_blocks_for(user))
        academic_year_id = request.query_params.get("academic_year")
        if academic_year_id:
            queryset = queryset.filter(academic_year_id=academic_year_id)
        active = request.query_params.get("active")
        if active == "true":
            queryset = queryset.filter(status=AssignmentStatus.ACTIVE)
        elif active == "false":
            queryset = queryset.filter(status__in=[AssignmentStatus.RELEASED, AssignmentStatus.CANCELLED])
        search = request.query_params.get("search", "").strip()
        if search:
            queryset = queryset.filter(
                Q(student__official_record__student_id__icontains=search)
                | Q(student__official_record__full_name__icontains=search)
                | Q(bed__room__room_number__icontains=search)
                | Q(bed__room__block__code__icontains=search)
            )
        return _paginate(request, queryset, BedAssignmentSerializer, self)


class MyPlacementView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role != UserRole.STUDENT:
            return Response({"detail": "This endpoint is only for student accounts."}, status=status.HTTP_403_FORBIDDEN)
        try:
            student = request.user.student_profile
        except StudentProfile.DoesNotExist:
            return Response({"detail": "No student profile is linked to this account."}, status=status.HTTP_404_NOT_FOUND)
        assignments = BedAssignment.objects.filter(
            student=student,
            status=AssignmentStatus.ACTIVE,
        ).select_related("student__official_record", "academic_year", "bed__room__block", "assigned_by")
        return Response(BedAssignmentSerializer(assignments, many=True).data)


class TransferOptionsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role != UserRole.STUDENT:
            return Response({"detail": "Only students may request transfer destination options."}, status=status.HTTP_403_FORBIDDEN)
        academic_year_id = request.query_params.get("academic_year")
        if not academic_year_id:
            return Response({"detail": "academic_year is required."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            student = request.user.student_profile
        except StudentProfile.DoesNotExist:
            return Response({"detail": "No student profile is linked to this account."}, status=status.HTTP_404_NOT_FOUND)
        academic_year = get_object_or_404(AcademicYear, pk=academic_year_id)
        try:
            beds = get_transfer_options(student=student, academic_year=academic_year)
        except PlacementOperationError as exc:
            return _operation_error(exc)
        return Response(BedSummarySerializer(beds, many=True).data)


class TransferRequestListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        queryset = TransferRequest.objects.select_related(
            "student__official_record", "academic_year", "current_assignment__bed__room__block",
            "requested_bed__room__block", "decided_by",
        )
        if user.is_superuser or user.role in {UserRole.SYSTEM_ADMIN, UserRole.COORDINATOR}:
            pass
        elif user.role == UserRole.STUDENT:
            try:
                queryset = queryset.filter(student=user.student_profile)
            except StudentProfile.DoesNotExist:
                return Response({"detail": "No student profile is linked to this account."}, status=status.HTTP_404_NOT_FOUND)
        else:
            return Response({"detail": "Access denied."}, status=status.HTTP_403_FORBIDDEN)
        transfer_status = request.query_params.get("status")
        if transfer_status in TransferStatus.values:
            queryset = queryset.filter(status=transfer_status)
        return _paginate(request, queryset, TransferRequestSerializer, self)

    def post(self, request):
        if request.user.role != UserRole.STUDENT:
            return Response({"detail": "Only students may submit transfer requests."}, status=status.HTTP_403_FORBIDDEN)
        try:
            student = request.user.student_profile
        except StudentProfile.DoesNotExist:
            return Response({"detail": "No student profile is linked to this account."}, status=status.HTTP_404_NOT_FOUND)
        serializer = TransferCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            transfer = create_transfer_request(
                student=student,
                academic_year_id=serializer.validated_data["academic_year"].id,
                requested_bed_id=serializer.validated_data["requested_bed"].id,
                reason=serializer.validated_data["reason"],
            )
        except PlacementOperationError as exc:
            return _operation_error(exc)
        transfer = TransferRequest.objects.select_related(
            "student__official_record", "academic_year", "current_assignment__bed__room__block",
            "requested_bed__room__block", "decided_by",
        ).get(pk=transfer.pk)
        return Response(TransferRequestSerializer(transfer).data, status=status.HTTP_201_CREATED)


class TransferDecisionView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, transfer_id):
        if not _is_coordinator(request.user):
            return Response({"detail": "Only the coordinator may decide transfer requests."}, status=status.HTTP_403_FORBIDDEN)
        serializer = TransferDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            transfer = decide_transfer_request(
                transfer_id=transfer_id,
                actor=request.user,
                decision=serializer.validated_data["decision"],
                decision_note=serializer.validated_data.get("decision_note", ""),
            )
        except PlacementOperationError as exc:
            return _operation_error(exc)
        transfer = TransferRequest.objects.select_related(
            "student__official_record", "academic_year", "current_assignment__bed__room__block",
            "requested_bed__room__block", "decided_by",
        ).get(pk=transfer.pk)
        return Response(TransferRequestSerializer(transfer).data)
