from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts.permissions import IsSystemAdministrator
from apps.audit.services import record_audit
from apps.students.models import (
    OfficialStudentRecord,
    RegistrationRequest,
    RegistrationStatus,
    RosterImportBatch,
    StudentProfile,
)
from apps.students.services.registration import (
    RegistrationWorkflowError,
    decide_registration_request,
    submit_student_registration,
)
from apps.students.services.roster_import import (
    RosterImportError,
    commit_roster_import,
    inspect_roster_file,
    parse_column_mapping,
    preview_roster_import,
    rejected_rows_csv,
    roster_template_workbook,
)
from .serializers import (
    OfficialStudentRecordCorrectionSerializer,
    OfficialStudentRecordSerializer,
    RegistrationStatusSerializer,
    RosterImportBatchSerializer,
    RosterImportRowSerializer,
    StudentProfileSerializer,
    StudentRegistrationSerializer,
)


class StudentRegistrationView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "registration"

    @method_decorator(csrf_protect)
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)

    def post(self, request):
        serializer = StudentRegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        data.pop("confirm_password", None)
        try:
            registration = submit_student_registration(data)
        except RegistrationWorkflowError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except IntegrityError:
            # A concurrent duplicate submission is deliberately indistinguishable publicly.
            existing = RegistrationRequest.objects.filter(
                student_id_submitted__iexact=data["student_id"].strip(),
                status__in=[RegistrationStatus.PENDING_ACTIVATION, RegistrationStatus.NEEDS_REVIEW],
            ).first()
            if existing is None:
                return Response(
                    {"detail": "The registration could not be processed. Please try again or contact student services."},
                    status=status.HTTP_409_CONFLICT,
                )
            registration = existing
        return Response(
            {
                "reference": str(registration.public_reference),
                "message": "Registration received. Use the reference to check its status. Account activation is subject to authorized review.",
            },
            status=status.HTTP_202_ACCEPTED,
        )


class RegistrationStatusView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, reference):
        registration = get_object_or_404(
            RegistrationRequest.objects.only("public_reference", "status", "submitted_at"),
            public_reference=reference,
        )
        status_data = RegistrationStatusSerializer(registration).data
        if registration.status in {RegistrationStatus.PENDING_ACTIVATION, RegistrationStatus.NEEDS_REVIEW}:
            # Do not reveal whether a guessed student ID or roster fields matched.
            status_data["status"] = "UNDER_REVIEW"
            status_data["message"] = "Your request has been received and is undergoing the required checks."
        elif registration.status == RegistrationStatus.APPROVED:
            status_data["message"] = "Your account has been activated. You can now sign in."
        elif registration.status == RegistrationStatus.SUPERSEDED:
            status_data["message"] = "A newer registration request has replaced this request. Check the reference from your latest submission."
        else:
            status_data["message"] = "Your request was not approved. Contact authorized student services staff."
        return Response(status_data)


class StudentSelfProfileView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        profile = get_object_or_404(
            StudentProfile.objects.select_related("official_record", "user"),
            user=request.user,
        )
        return Response(StudentProfileSerializer(profile).data)

    def patch(self, request):
        profile = get_object_or_404(StudentProfile, user=request.user)
        serializer = StudentProfileSerializer(profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class RosterImportInspectView(APIView):
    """Read spreadsheet headers and suggest column mappings. No records are saved."""

    permission_classes = [IsSystemAdministrator]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        uploaded_file = request.FILES.get("file")
        if uploaded_file is None:
            return Response({"detail": "Select a CSV or XLSX roster file."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            return Response(inspect_roster_file(uploaded_file))
        except RosterImportError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class RosterImportTemplateView(APIView):
    permission_classes = [IsSystemAdministrator]

    def get(self, request):
        response = HttpResponse(
            roster_template_workbook(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = 'attachment; filename="adigrat-roster-template.xlsx"'
        return response


class RosterImportListCreateView(APIView):
    permission_classes = [IsSystemAdministrator]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get(self, request):
        batches = RosterImportBatch.objects.select_related("uploaded_by").order_by("-created_at")[:100]
        return Response(RosterImportBatchSerializer(batches, many=True).data)

    def post(self, request):
        uploaded_file = request.FILES.get("file")
        if uploaded_file is None:
            return Response({"detail": "Select a CSV or XLSX roster file."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            mapping = parse_column_mapping(request.data.get("column_mapping"))
            batch = preview_roster_import(uploaded_file, request.user, mapping)
        except RosterImportError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        rows = batch.rows.order_by("row_number")[:100]
        payload = RosterImportBatchSerializer(batch).data
        payload["preview_rows"] = RosterImportRowSerializer(rows, many=True).data
        payload["preview_truncated"] = batch.total_rows > 100
        return Response(payload, status=status.HTTP_201_CREATED)


class RosterImportDetailView(APIView):
    permission_classes = [IsSystemAdministrator]

    def get(self, request, batch_id):
        batch = get_object_or_404(
            RosterImportBatch.objects.select_related("uploaded_by"),
            pk=batch_id,
        )
        page = batch.rows.order_by("row_number")[:100]
        payload = RosterImportBatchSerializer(batch).data
        payload["preview_rows"] = RosterImportRowSerializer(page, many=True).data
        payload["preview_truncated"] = batch.total_rows > 100
        return Response(payload)


class RosterImportCommitView(APIView):
    permission_classes = [IsSystemAdministrator]

    def post(self, request, batch_id):
        try:
            batch = commit_roster_import(batch_id, request.user)
        except RosterImportBatch.DoesNotExist:
            return Response({"detail": "Roster import was not found."}, status=status.HTTP_404_NOT_FOUND)
        except RosterImportError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response(RosterImportBatchSerializer(batch).data)


class RosterImportRejectedView(APIView):
    permission_classes = [IsSystemAdministrator]

    def get(self, request, batch_id):
        batch = get_object_or_404(RosterImportBatch, pk=batch_id)
        response = HttpResponse(rejected_rows_csv(batch), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="rejected-roster-rows-{batch.id}.csv"'
        return response


class RegistrationRequestListView(APIView):
    permission_classes = [IsSystemAdministrator]

    def get(self, request):
        queryset = RegistrationRequest.objects.select_related("official_record", "user", "reviewed_by")
        status_filter = request.query_params.get("status")
        allowed_statuses = {value for value, _label in RegistrationStatus.choices}
        if status_filter in allowed_statuses:
            queryset = queryset.filter(status=status_filter)
        rows = queryset.order_by("-submitted_at")[:200]
        return Response([
            {
                "id": str(row.id),
                "reference": str(row.public_reference),
                "student_id": row.student_id_submitted,
                "full_name": row.full_name_submitted,
                "department": row.department_submitted,
                "batch": row.batch_submitted,
                "gender": row.gender_submitted,
                "status": row.status,
                "internal_reason": row.internal_reason,
                "submitted_at": row.submitted_at,
                "review_note": row.review_note,
            }
            for row in rows
        ])


class OfficialStudentRecordListView(APIView):
    """Search and inspect official student records; administrator only."""

    permission_classes = [IsSystemAdministrator]

    def get(self, request):
        queryset = OfficialStudentRecord.objects.all().order_by("student_id")
        search = request.query_params.get("search", "").strip()
        if search:
            queryset = queryset.filter(
                Q(student_id__icontains=search)
                | Q(full_name__icontains=search)
                | Q(department_value__icontains=search)
            )
        paginator = PageNumberPagination()
        paginator.page_size = 25
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = OfficialStudentRecordSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)


class OfficialStudentRecordCorrectionView(APIView):
    """Correct approved roster fields with a mandatory reason and an audit event."""

    permission_classes = [IsSystemAdministrator]

    def patch(self, request, record_id):
        serializer = OfficialStudentRecordCorrectionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = dict(serializer.validated_data)
        reason = values.pop("correction_reason").strip()

        with transaction.atomic():
            record = get_object_or_404(
                OfficialStudentRecord.objects.select_for_update(), pk=record_id
            )
            changed_fields = [
                field for field, value in values.items()
                if getattr(record, field) != value
            ]
            if not changed_fields:
                return Response(
                    {"detail": "The supplied values do not change the official record."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            before = {field: getattr(record, field) for field in changed_fields}

            eligibility_fields = {"gender_value", "department_value", "batch_value"}
            if eligibility_fields.intersection(changed_fields):
                from apps.dormitories.models import Bed
                from apps.placements.models import AcademicYear, AssignmentStatus, BedAssignment
                from apps.placements.services.eligibility import (
                    build_placement_context,
                    get_rules,
                    validate_specific_bed,
                )

                student = StudentProfile.objects.select_related("user").filter(
                    official_record=record
                ).first()
                if student is not None:
                    active_assignments = list(
                        BedAssignment.objects.filter(
                            student=student,
                            status=AssignmentStatus.ACTIVE,
                        ).select_related("academic_year").order_by("bed_id")
                    )
                    if active_assignments:
                        bed_ids = [assignment.bed_id for assignment in active_assignments]
                        locked_beds = list(
                            Bed.objects.select_for_update()
                            .filter(pk__in=bed_ids)
                            .select_related("room", "room__block")
                            .prefetch_related(
                                "room__compatible_gender_categories",
                                "room__block__compatible_gender_categories",
                            )
                            .order_by("id")
                        )
                        beds_by_id = {bed.id: bed for bed in locked_beds}

                        # Validate proposed authoritative values against every active
                        # placement before saving them. The record remains unchanged
                        # in PostgreSQL unless every academic-year assignment remains
                        # compatible with its current rules.
                        for field, value in values.items():
                            setattr(record, field, value)
                        student.official_record = record

                        academic_years = AcademicYear.objects.filter(
                            pk__in={assignment.academic_year_id for assignment in active_assignments}
                        ).order_by("id")
                        rules_by_year = {
                            year.id: get_rules(year, lock=True)
                            for year in academic_years
                        }
                        for assignment in active_assignments:
                            bed = beds_by_id.get(assignment.bed_id)
                            if bed is None:
                                return Response(
                                    {"code": "ACTIVE_ASSIGNMENT_BED_MISSING", "detail": "An active placement references a bed that no longer exists; roster correction is blocked."},
                                    status=status.HTTP_409_CONFLICT,
                                )
                            context = build_placement_context(
                                beds=[bed],
                                academic_year=assignment.academic_year,
                            )
                            context.active_student_ids.discard(str(student.id))
                            valid, code, message = validate_specific_bed(
                                student=student,
                                bed=bed,
                                context=context,
                                rules=rules_by_year[assignment.academic_year_id],
                                allow_occupied=True,
                            )
                            if not valid:
                                return Response(
                                    {
                                        "code": "ROSTER_CORRECTION_WOULD_INVALIDATE_PLACEMENT",
                                        "detail": f"The correction would invalidate the active placement for {record.student_id}: {message}",
                                        "reason_code": code,
                                    },
                                    status=status.HTTP_409_CONFLICT,
                                )

            for field in changed_fields:
                setattr(record, field, values[field])
            record.save(update_fields=[*changed_fields, "updated_at"])
            after = {field: getattr(record, field) for field in changed_fields}
            record_audit(
                actor=request.user,
                action="roster_record.corrected",
                entity_type="OfficialStudentRecord",
                object_id=record.id,
                metadata={"before": before, "after": after, "reason": reason},
            )
        return Response(OfficialStudentRecordSerializer(record).data)


class RegistrationRequestDecisionView(APIView):
    permission_classes = [IsSystemAdministrator]

    def post(self, request, request_id):
        decision = str(request.data.get("decision", "")).lower()
        note = str(request.data.get("note", ""))
        try:
            registration = decide_registration_request(
                request_id,
                decision=decision,
                reviewer=request.user,
                note=note,
            )
        except RegistrationRequest.DoesNotExist:
            return Response({"detail": "Registration request was not found."}, status=status.HTTP_404_NOT_FOUND)
        except RegistrationWorkflowError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response(RegistrationStatusSerializer(registration).data)
