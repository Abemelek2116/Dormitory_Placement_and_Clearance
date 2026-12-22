"""Role-scoped, database-derived dashboard and reporting APIs."""

import csv
import uuid

from django.db.models import Q
from django.http import HttpResponse
from django.utils.dateparse import parse_date
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import UserRole
from apps.clearance.models import ClearanceRequest, ClearanceStatus
from apps.dormitories.models import DormitoryBlock, Room
from apps.dormitories.services.access import (
    annotate_block_occupancy,
    annotate_room_occupancy,
    visible_blocks_for,
)
from apps.placements.models import AcademicYear, AssignmentStatus, BedAssignment
from apps.reports.services import dashboard_for_user, selected_academic_year

EXPORT_LIMIT = 20000


def _staff_report_scope(user):
    if user.is_superuser or user.role in {UserRole.SYSTEM_ADMIN, UserRole.COORDINATOR}:
        return "CAMPUS", None
    if user.role == UserRole.PROCTOR:
        return "BLOCK", visible_blocks_for(user).filter(is_active=True)
    return "NONE", None


def _safe_csv_cell(value):
    """Neutralize text that spreadsheet applications could interpret as a formula."""
    if not isinstance(value, str):
        return value
    probe = value.lstrip()
    if probe.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def _csv_response(filename, columns, rows):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow(columns)
    for row in rows:
        writer.writerow([_safe_csv_cell(value) for value in row])
    return response


def _paginate(request, rows, view, page_size=25):
    paginator = PageNumberPagination()
    paginator.page_size = page_size
    paginator.page_size_query_param = "page_size"
    paginator.max_page_size = 100
    page = paginator.paginate_queryset(rows, request, view=view)
    return paginator.get_paginated_response(page)


def _query_uuid_error(request, key):
    raw = request.query_params.get(key)
    if not raw:
        return None
    try:
        uuid.UUID(str(raw))
    except (ValueError, TypeError):
        return Response({"code": "INVALID_IDENTIFIER", "detail": f"{key} must be a valid UUID."}, status=status.HTTP_400_BAD_REQUEST)
    return None


def _year_filter(queryset, request, field="academic_year_id"):
    year_id = request.query_params.get("academic_year")
    if year_id:
        return queryset.filter(**{field: uuid.UUID(str(year_id))})
    active = AcademicYear.objects.filter(is_active=True).order_by("-created_at").first()
    if active:
        return queryset.filter(**{field: active.id})
    return queryset.none()




def _apply_ordering(queryset, request, ordering_fields, default_key):
    """Apply a validated, stable ordering without exposing arbitrary ORM field paths."""
    raw = request.query_params.get("ordering", default_key).strip() or default_key
    descending = raw.startswith("-")
    key = raw[1:] if descending else raw
    field = ordering_fields.get(key)
    if field is None:
        allowed = ", ".join(sorted(ordering_fields))
        return None, Response(
            {"code": "INVALID_ORDERING", "detail": f"ordering must be one of: {allowed} (prefix with - for descending)."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    fields = list(field) if isinstance(field, (tuple, list)) else [field]
    if descending:
        fields[0] = f"-{fields[0]}"
    return queryset.order_by(*fields, "pk"), None


def _validate_date_filter(request, key):
    raw = request.query_params.get(key)
    if not raw:
        return None, None
    parsed = parse_date(raw)
    if parsed is None:
        return None, Response({"code": "INVALID_DATE", "detail": f"{key} must use YYYY-MM-DD."}, status=status.HTTP_400_BAD_REQUEST)
    return parsed, None


class DashboardView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        year_id = request.query_params.get("academic_year")
        year = selected_academic_year(year_id)
        if year_id and year is None:
            return Response({"code": "ACADEMIC_YEAR_NOT_FOUND", "detail": "The selected academic year does not exist."}, status=status.HTTP_404_NOT_FOUND)
        return Response(dashboard_for_user(request.user, year))


class OccupancyReportView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        scope, blocks = _staff_report_scope(request.user)
        if scope == "NONE":
            return Response({"detail": "Occupancy reports are available to authorized dormitory staff."}, status=status.HTTP_403_FORBIDDEN)

        search = request.query_params.get("search", "").strip()
        identifier_error = _query_uuid_error(request, "block")
        if identifier_error:
            return identifier_error
        block_id = request.query_params.get("block")
        level = request.query_params.get("level", "blocks")
        block_queryset = DormitoryBlock.objects.filter(is_active=True) if scope == "CAMPUS" else blocks
        if block_id:
            block_queryset = block_queryset.filter(pk=block_id)

        exporting = request.query_params.get("format") == "csv"
        if level == "rooms":
            queryset = annotate_room_occupancy(
                Room.objects.filter(block__in=block_queryset, is_active=True, block__is_active=True)
            ).select_related("block")
            if search:
                queryset = queryset.filter(
                    Q(room_number__icontains=search)
                    | Q(block__code__icontains=search)
                    | Q(block__name__icontains=search)
                )
            queryset, ordering_error = _apply_ordering(
                queryset, request,
                {"block": ("block__code", "room_number"), "room": "room_number", "beds": "active_bed_count", "occupied": "occupied_bed_count"},
                "block",
            )
            if ordering_error:
                return ordering_error

            def room_row(item):
                beds = item.active_bed_count or 0
                occupied = item.occupied_bed_count or 0
                return {
                    "id": str(item.id),
                    "block_code": item.block.code,
                    "block_name": item.block.name,
                    "room_number": item.room_number,
                    "beds": beds,
                    "occupied": occupied,
                    "available": max(0, beds - occupied),
                    "occupancy_percent": round((occupied / beds) * 100, 1) if beds else 0.0,
                }

            if exporting:
                if queryset.count() > EXPORT_LIMIT:
                    return Response({"code": "EXPORT_TOO_LARGE", "detail": f"Narrow the filters to export no more than {EXPORT_LIMIT} rows."}, status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
                return _csv_response(
                    "dormitory-room-occupancy.csv",
                    ["Block code", "Block name", "Room", "Active beds", "Occupied beds", "Available beds", "Occupancy percent"],
                    ([row["block_code"], row["block_name"], row["room_number"], row["beds"], row["occupied"], row["available"], row["occupancy_percent"]] for row in (room_row(item) for item in queryset.iterator(chunk_size=1000))),
                )

            page = _paginate(request, queryset, self)
            page.data["results"] = [room_row(item) for item in page.data["results"]]
            return page

        if level == "blocks":
            queryset = annotate_block_occupancy(block_queryset)
            if search:
                queryset = queryset.filter(Q(code__icontains=search) | Q(name__icontains=search))
            queryset, ordering_error = _apply_ordering(
                queryset, request,
                {"block": "code", "name": "name", "beds": "active_bed_count", "occupied": "occupied_bed_count"},
                "block",
            )
            if ordering_error:
                return ordering_error

            def block_row(item):
                beds = item.active_bed_count or 0
                occupied = item.occupied_bed_count or 0
                return {
                    "id": str(item.id),
                    "block_code": item.code,
                    "block_name": item.name,
                    "rooms": item.active_room_count or 0,
                    "beds": beds,
                    "occupied": occupied,
                    "available": max(0, beds - occupied),
                    "occupancy_percent": round((occupied / beds) * 100, 1) if beds else 0.0,
                }

            if exporting:
                if queryset.count() > EXPORT_LIMIT:
                    return Response({"code": "EXPORT_TOO_LARGE", "detail": f"Narrow the filters to export no more than {EXPORT_LIMIT} rows."}, status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
                return _csv_response(
                    "dormitory-block-occupancy.csv",
                    ["Block code", "Block name", "Active rooms", "Active beds", "Occupied beds", "Available beds", "Occupancy percent"],
                    ([row["block_code"], row["block_name"], row["rooms"], row["beds"], row["occupied"], row["available"], row["occupancy_percent"]] for row in (block_row(item) for item in queryset.iterator(chunk_size=1000))),
                )

            page = _paginate(request, queryset, self)
            page.data["results"] = [block_row(item) for item in page.data["results"]]
            return page

        return Response({"code": "INVALID_LEVEL", "detail": "level must be blocks or rooms."}, status=status.HTTP_400_BAD_REQUEST)


class PlacementReportView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        scope, blocks = _staff_report_scope(request.user)
        if scope == "NONE":
            return Response({"detail": "Placement reports are available to authorized dormitory staff."}, status=status.HTTP_403_FORBIDDEN)
        queryset = BedAssignment.objects.select_related(
            "student__official_record", "bed__room__block", "academic_year", "assigned_by"
        ).all()
        if scope == "BLOCK":
            queryset = queryset.filter(bed__room__block__in=blocks)
        identifier_error = _query_uuid_error(request, "academic_year") or _query_uuid_error(request, "block")
        if identifier_error:
            return identifier_error
        queryset = _year_filter(queryset, request)
        status_filter = request.query_params.get("status")
        if status_filter and status_filter not in AssignmentStatus.values:
            return Response({"code": "INVALID_STATUS", "detail": "The requested placement status is not supported."}, status=status.HTTP_400_BAD_REQUEST)
        if status_filter:
            queryset = queryset.filter(status=status_filter)
        block_id = request.query_params.get("block")
        if block_id:
            queryset = queryset.filter(bed__room__block_id=block_id)
        search = request.query_params.get("search", "").strip()
        if search:
            queryset = queryset.filter(
                Q(student__official_record__student_id__icontains=search)
                | Q(student__official_record__full_name__icontains=search)
                | Q(student__official_record__department_value__icontains=search)
                | Q(student__official_record__batch_value__icontains=search)
                | Q(bed__room__block__code__icontains=search)
                | Q(bed__room__room_number__icontains=search)
            )
        rows_qs, ordering_error = _apply_ordering(
            queryset, request,
            {"student": "student__official_record__student_id", "block": ("bed__room__block__code", "bed__room__room_number", "student__official_record__student_id"), "assigned": "assigned_at", "status": "status"},
            "block",
        )
        if ordering_error:
            return ordering_error
        if request.query_params.get("format") == "csv":
            if rows_qs.count() > EXPORT_LIMIT:
                return Response({"code": "EXPORT_TOO_LARGE", "detail": f"Narrow the filters to export no more than {EXPORT_LIMIT} rows."}, status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
            rows = rows_qs.iterator(chunk_size=1000)
            return _csv_response("dormitory-placement-report.csv", [
                "Student ID", "Student name", "Gender", "Department", "Batch", "Academic year", "Block", "Room", "Bed", "Status", "Assigned at", "Released at", "Assigned by"
            ], ([
                row.student.official_record.student_id,
                row.student.official_record.full_name,
                row.student.official_record.gender_value,
                row.student.official_record.department_value,
                row.student.official_record.batch_value,
                row.academic_year.name,
                row.bed.room.block.code,
                row.bed.room.room_number,
                row.bed.bed_label,
                row.get_status_display(),
                row.assigned_at,
                row.released_at or "",
                row.assigned_by.get_full_name() or row.assigned_by.username,
            ] for row in rows))
        page = _paginate(request, rows_qs, self)
        page.data["results"] = [{
            "id": str(row.id),
            "student_id": row.student.official_record.student_id,
            "student_name": row.student.official_record.full_name,
            "gender": row.student.official_record.gender_value,
            "department": row.student.official_record.department_value,
            "batch": row.student.official_record.batch_value,
            "academic_year": row.academic_year.name,
            "block_code": row.bed.room.block.code,
            "room_number": row.bed.room.room_number,
            "bed_label": row.bed.bed_label,
            "status": row.status,
            "status_label": row.get_status_display(),
            "assigned_at": row.assigned_at,
            "released_at": row.released_at,
            "assigned_by": row.assigned_by.get_full_name() or row.assigned_by.username,
        } for row in page.data["results"]]
        return page


class ClearanceReportView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        scope, blocks = _staff_report_scope(request.user)
        if scope == "NONE":
            return Response({"detail": "Clearance reports are available to authorized dormitory staff."}, status=status.HTTP_403_FORBIDDEN)
        queryset = ClearanceRequest.objects.select_related(
            "assignment__student__official_record",
            "assignment__academic_year",
            "assignment__bed__room__block",
            "decided_by",
        )
        if scope == "BLOCK":
            queryset = queryset.filter(assignment__bed__room__block__in=blocks)
        identifier_error = _query_uuid_error(request, "academic_year") or _query_uuid_error(request, "block")
        if identifier_error:
            return identifier_error
        queryset = _year_filter(queryset, request, field="assignment__academic_year_id")
        status_filter = request.query_params.get("status")
        if status_filter and status_filter not in ClearanceStatus.values:
            return Response({"code": "INVALID_STATUS", "detail": "The requested clearance status is not supported."}, status=status.HTTP_400_BAD_REQUEST)
        if status_filter:
            queryset = queryset.filter(status=status_filter)
        block_id = request.query_params.get("block")
        if block_id:
            queryset = queryset.filter(assignment__bed__room__block_id=block_id)
        search = request.query_params.get("search", "").strip()
        if search:
            queryset = queryset.filter(
                Q(assignment__student__official_record__student_id__icontains=search)
                | Q(assignment__student__official_record__full_name__icontains=search)
                | Q(assignment__bed__room__block__code__icontains=search)
                | Q(assignment__bed__room__room_number__icontains=search)
            )
        from_date, date_error = _validate_date_filter(request, "from_date")
        if date_error:
            return date_error
        to_date, date_error = _validate_date_filter(request, "to_date")
        if date_error:
            return date_error
        if from_date:
            queryset = queryset.filter(submitted_at__date__gte=from_date)
        if to_date:
            queryset = queryset.filter(submitted_at__date__lte=to_date)
        if from_date and to_date and from_date > to_date:
            return Response({"code": "INVALID_DATE_RANGE", "detail": "from_date cannot be later than to_date."}, status=status.HTTP_400_BAD_REQUEST)
        queryset, ordering_error = _apply_ordering(
            queryset, request,
            {"submitted": "submitted_at", "student": "assignment__student__official_record__student_id", "status": "status", "block": "assignment__bed__room__block__code"},
            "-submitted",
        )
        if ordering_error:
            return ordering_error

        if request.query_params.get("format") == "csv":
            if queryset.count() > EXPORT_LIMIT:
                return Response({"code": "EXPORT_TOO_LARGE", "detail": f"Narrow the filters to export no more than {EXPORT_LIMIT} rows."}, status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
            rows = queryset.iterator(chunk_size=1000)
            return _csv_response("dormitory-clearance-report.csv", [
                "Student ID", "Student name", "Academic year", "Block", "Room", "Bed", "Status", "Hold reason", "Submitted at", "Decided at", "Approved at", "Decided by"
            ], ([
                row.assignment.student.official_record.student_id,
                row.assignment.student.official_record.full_name,
                row.assignment.academic_year.name,
                row.assignment.bed.room.block.code,
                row.assignment.bed.room.room_number,
                row.assignment.bed.bed_label,
                row.get_status_display(),
                row.hold_reason,
                row.submitted_at,
                row.decided_at or "",
                row.approved_at or "",
                (row.decided_by.get_full_name() or row.decided_by.username) if row.decided_by else "",
            ] for row in rows))
        page = _paginate(request, queryset, self)
        page.data["results"] = [{
            "id": str(row.id),
            "student_id": row.assignment.student.official_record.student_id,
            "student_name": row.assignment.student.official_record.full_name,
            "academic_year": row.assignment.academic_year.name,
            "block_code": row.assignment.bed.room.block.code,
            "room_number": row.assignment.bed.room.room_number,
            "bed_label": row.assignment.bed.bed_label,
            "status": row.status,
            "status_label": row.get_status_display(),
            "hold_reason": row.hold_reason,
            "submitted_at": row.submitted_at,
            "decided_at": row.decided_at,
            "approved_at": row.approved_at,
            "decided_by": (row.decided_by.get_full_name() or row.decided_by.username) if row.decided_by else "",
        } for row in page.data["results"]]
        return page
