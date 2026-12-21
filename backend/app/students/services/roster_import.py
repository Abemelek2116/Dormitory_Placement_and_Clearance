"""Validated, preview-first CSV/XLSX roster import workflow."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import unicodedata
from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone
from openpyxl import Workbook, load_workbook

from apps.audit.services import record_audit
from apps.students.models import (
    OfficialStudentRecord,
    RosterImportBatch,
    RosterImportRow,
    RosterImportStatus,
    RosterRowStatus,
)

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_ROWS = 10_000
REQUIRED_FIELDS = ("student_id", "full_name", "gender", "department", "batch")
NAME_PART_FIELDS = ("first_name", "father_name", "grandfather_name")
OPTIONAL_FIELDS = ("academic_year", "student_status", "official_email", *NAME_PART_FIELDS)
MAPPING_FIELDS = (*REQUIRED_FIELDS, *OPTIONAL_FIELDS)
FIELD_LIMITS = {
    "student_id": 50,
    "full_name": 200,
    "gender": 80,
    "department": 150,
    "batch": 80,
    "academic_year": 20,
    "student_status": 40,
    "official_email": 254,
    "first_name": 80,
    "father_name": 80,
    "grandfather_name": 80,
}
HEADER_ALIASES = {
    "student_id": {"student id", "studentid", "id", "registration number", "reg no", "registration no"},
    "full_name": {"full name", "student name", "name"},
    "first_name": {"first name", "firstname", "given name"},
    "father_name": {"father name", "fathers name", "fathername", "middle name"},
    "grandfather_name": {"grandfather name", "grand father name", "grandfathername", "last name", "surname"},
    "gender": {"gender", "sex"},
    "department": {"department", "program", "field of study"},
    "batch": {"batch", "academic batch", "class year", "admission year", "year"},
    "academic_year": {"academic year", "academicyear", "year of study"},
    "student_status": {"student status", "status", "enrollment status"},
    "official_email": {"official email", "email", "student email", "email address"},
}
GENDER_ALIASES = {
    "m": "Male",
    "male": "Male",
    "f": "Female",
    "female": "Female",
}
STATUS_ALIASES = {
    "active": "Active",
    "inactive": "Inactive",
    "enrolled": "Enrolled",
    "regular": "Regular",
    "current": "Current",
    "graduated": "Graduated",
    "graduate": "Graduated",
    "withdrawn": "Withdrawn",
    "suspended": "Suspended",
    "deferred": "Deferred",
    "dismissed": "Dismissed",
    "dropped": "Dropped",
    "transferred": "Transferred",
    "readmitted": "Readmitted",
    "probation": "Probation",
    "completed": "Completed",
    "discontinued": "Discontinued",
    "on leave": "On leave",
    "leave": "On leave",
}
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
YEAR_PATTERN = re.compile(r"^(19|20)\d{2}$")
YEAR_RANGE_PATTERN = re.compile(r"^(19|20)\d{2}\s*[/\-]\s*(19|20)\d{2}$")


class RosterImportError(ValueError):
    """A safe, user-displayable roster import validation error."""


def normalize_text(value: Any) -> str:
    """Normalize whitespace and Unicode for matching, without guessing policy."""
    if value is None:
        return ""
    text = unicodedata.normalize("NFKC", str(value))
    return " ".join(text.strip().split())


def cell_to_text(value: Any) -> str:
    """Turn spreadsheet cells into text, including whole numbers stored as 2024.0."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return normalize_text(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return normalize_text(format(value, "f")).rstrip("0").rstrip(".")
    text = normalize_text(value)
    if re.fullmatch(r"\d+\.0+", text):
        return text.split(".", 1)[0]
    return text


def normalize_student_id(value: Any) -> str:
    """Student identifiers are trimmed and compared case-insensitively."""
    return cell_to_text(value).upper()


def comparison_key(value: Any) -> str:
    return normalize_text(value).casefold()


def _header_key(value: Any) -> str:
    return re.sub(r"[\s_\-./]+", " ", cell_to_text(value)).casefold()


def _header_lookup(headers: list[str]) -> dict[str, str]:
    lookup: dict[str, str] = {}
    for header in headers:
        key = _header_key(header)
        if key and key not in lookup:
            lookup[key] = header
    return lookup


def _match_header(headers: list[str], field: str) -> str:
    lookup = _header_lookup(headers)
    for key, original in lookup.items():
        if key in HEADER_ALIASES[field]:
            return original
    return ""


def suggest_column_mapping(headers: list[str]) -> dict[str, Any]:
    """Detect the university roster columns, including split Ethiopian name fields."""
    mapping: dict[str, Any] = {field: _match_header(headers, field) for field in MAPPING_FIELDS}
    mapping["compose_full_name"] = not mapping["full_name"] and bool(mapping["first_name"])
    if mapping["compose_full_name"]:
        mapping["full_name"] = ""
    return mapping


def missing_mapping_fields(mapping: dict[str, Any]) -> list[str]:
    missing = [
        field for field in ("student_id", "gender", "department", "batch")
        if not normalize_text(mapping.get(field, ""))
    ]
    if mapping.get("compose_full_name"):
        if not normalize_text(mapping.get("first_name", "")):
            missing.append("first_name")
    elif not normalize_text(mapping.get("full_name", "")):
        missing.append("full_name")
    return missing


def _mapping_error(missing: list[str]) -> str:
    return (
        "Could not identify these columns: "
        + ", ".join(missing)
        + ". Choose the matching spreadsheet headers. A full name can be one column "
        + "(full_name, Full Name, or Student Name), or it can be built from "
        + "first_name, father_name, and grandfather_name."
    )


def _resolve_mapping(mapping: dict[str, Any] | None, headers: list[str]) -> dict[str, Any]:
    if mapping is None:
        resolved = suggest_column_mapping(headers)
    else:
        if not isinstance(mapping, dict):
            raise RosterImportError("Column mapping must be an object.")
        resolved = suggest_column_mapping(headers)
        resolved.update({key: mapping.get(key, resolved.get(key, "")) for key in MAPPING_FIELDS})
        if "compose_full_name" in mapping:
            resolved["compose_full_name"] = bool(mapping.get("compose_full_name"))
        elif normalize_text(mapping.get("full_name", "")):
            resolved["compose_full_name"] = False
        lookup = _header_lookup(headers)
        for field in MAPPING_FIELDS:
            requested = normalize_text(resolved.get(field, ""))
            if not requested:
                resolved[field] = ""
                continue
            source = lookup.get(_header_key(requested))
            if source is None:
                raise RosterImportError(f"The mapped column '{requested}' is not in this file.")
            resolved[field] = source
    missing = missing_mapping_fields(resolved)
    if missing:
        raise RosterImportError(_mapping_error(missing))
    used: list[str] = []
    fields = ["student_id", "gender", "department", "batch", "academic_year", "student_status", "official_email"]
    fields.extend(list(NAME_PART_FIELDS) if resolved.get("compose_full_name") else ["full_name"])
    for field in fields:
        header = normalize_text(resolved.get(field, ""))
        if header:
            used.append(_header_key(header))
    if len(used) != len(set(used)):
        raise RosterImportError("Each roster field must map to a different column.")
    return resolved


def _file_payload(uploaded_file) -> tuple[bytes, str, str, str]:
    filename = cell_to_text(getattr(uploaded_file, "name", "roster.csv")) or "roster.csv"
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if extension not in {"csv", "xlsx"}:
        raise RosterImportError("Only CSV and XLSX roster files are accepted.")
    uploaded_file.seek(0)
    payload = uploaded_file.read(MAX_UPLOAD_BYTES + 1)
    uploaded_file.seek(0)
    if not payload:
        raise RosterImportError("The uploaded file is empty.")
    if len(payload) > MAX_UPLOAD_BYTES:
        raise RosterImportError("The uploaded file exceeds the 10 MB size limit.")
    return payload, filename, hashlib.sha256(payload).hexdigest(), extension


def _table_from_payload(payload: bytes, extension: str) -> tuple[list[str], list[list[str]]]:
    if extension == "csv":
        try:
            text = payload.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise RosterImportError("CSV files must use UTF-8 encoding.") from exc
        sample = text[:4096]
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        reader = csv.reader(io.StringIO(text), dialect=dialect)
        rows = list(reader)
    else:
        try:
            workbook = load_workbook(io.BytesIO(payload), read_only=True, data_only=True)
            worksheet = workbook.worksheets[0]
            rows = [list(values) for values in worksheet.iter_rows(values_only=True)]
            workbook.close()
        except RosterImportError:
            raise
        except Exception as exc:
            raise RosterImportError("The XLSX file could not be read. Verify that it is a valid Excel workbook.") from exc
    if not rows:
        raise RosterImportError("The file must contain a header row.")
    headers = [cell_to_text(value) for value in rows[0]]
    if not any(headers):
        raise RosterImportError("The first row must contain the column headers.")
    data_rows = [[cell_to_text(value) for value in row] for row in rows[1:]]
    if len(data_rows) > MAX_ROWS:
        raise RosterImportError(f"The roster exceeds the {MAX_ROWS:,}-row import limit.")
    return headers, data_rows


def _row_dict(headers: list[str], values: list[str]) -> dict[str, str]:
    raw: dict[str, str] = {}
    for index, header in enumerate(headers):
        key = _header_key(header)
        if not key or key in raw:
            continue
        raw[key] = values[index] if index < len(values) else ""
    return raw


def _mapped_value(raw: dict[str, str], header: str) -> str:
    if not header:
        return ""
    return raw.get(_header_key(header), "")


def normalize_gender(value: Any) -> tuple[str, str]:
    text = cell_to_text(value)
    canonical = GENDER_ALIASES.get(text.casefold().rstrip("."))
    if canonical:
        return canonical, ""
    if not text:
        return "", "Gender is required."
    if not re.search(r"[A-Za-z]", text):
        return text, "Gender is not valid. Use Male or Female. M and F are also accepted."
    return text, ""


def normalize_academic_year(value: Any) -> tuple[str, str]:
    text = cell_to_text(value)
    if not text:
        return "", ""
    if YEAR_PATTERN.fullmatch(text):
        return text, ""
    if YEAR_RANGE_PATTERN.fullmatch(text):
        return re.sub(r"\s+", "", text), ""
    return text, "Academic year must be a four-digit year such as 2024, or a range such as 2024/2025."


def normalize_student_status(value: Any) -> tuple[str, str]:
    text = cell_to_text(value)
    if not text:
        return "", ""
    canonical = STATUS_ALIASES.get(text.casefold())
    if canonical:
        return canonical, ""
    accepted = ", ".join(sorted(set(STATUS_ALIASES.values())))
    return text, f"Student status '{text}' is not accepted. Use one of: {accepted}."


def normalize_email(value: Any) -> tuple[str, str]:
    text = cell_to_text(value)
    if not text:
        return "", ""
    if EMAIL_PATTERN.fullmatch(text):
        return text, ""
    return text, "Official email is not a valid email address."


def _extract_row(raw: dict[str, str], mapping: dict[str, Any], row_number: int) -> tuple[dict[str, str], list[str]]:
    first_name = normalize_text(_mapped_value(raw, mapping.get("first_name", "")))
    father_name = normalize_text(_mapped_value(raw, mapping.get("father_name", "")))
    grandfather_name = normalize_text(_mapped_value(raw, mapping.get("grandfather_name", "")))
    if mapping.get("compose_full_name"):
        full_name = " ".join(part for part in (first_name, father_name, grandfather_name) if part)
    else:
        full_name = normalize_text(_mapped_value(raw, mapping.get("full_name", "")))
    gender, gender_error = normalize_gender(_mapped_value(raw, mapping.get("gender", "")))
    academic_year, year_error = normalize_academic_year(_mapped_value(raw, mapping.get("academic_year", "")))
    student_status, status_error = normalize_student_status(_mapped_value(raw, mapping.get("student_status", "")))
    official_email, email_error = normalize_email(_mapped_value(raw, mapping.get("official_email", "")))
    values = {
        "student_id": normalize_student_id(_mapped_value(raw, mapping.get("student_id", ""))),
        "full_name": full_name,
        "first_name": first_name,
        "father_name": father_name,
        "grandfather_name": grandfather_name,
        "gender_value": gender,
        "department_value": normalize_text(_mapped_value(raw, mapping.get("department", ""))),
        "batch_value": cell_to_text(_mapped_value(raw, mapping.get("batch", ""))),
        "academic_year": academic_year,
        "student_status": student_status,
        "official_email": official_email,
    }
    errors: list[str] = []
    required_labels = (
        ("student_id", "Student ID"),
        ("full_name", "Full name"),
        ("department_value", "Department"),
        ("batch_value", "Batch"),
    )
    for field, label in required_labels:
        if not values[field]:
            errors.append(f"Row {row_number}: {label} is required.")
        elif len(values[field]) > FIELD_LIMITS["gender" if field == "gender_value" else field.replace("_value", "")]:
            errors.append(f"Row {row_number}: {label} is too long.")
    if gender_error:
        errors.append(f"Row {row_number}: {gender_error}")
    elif len(gender) > FIELD_LIMITS["gender"]:
        errors.append(f"Row {row_number}: Gender is too long.")
    for message in (year_error, status_error, email_error):
        if message:
            errors.append(f"Row {row_number}: {message}")
    if row_number < 2:
        errors.append(f"Row {row_number}: Invalid source row number.")
    return values, errors


def _blank_row(values: dict[str, str]) -> bool:
    return not any(values.values())


def inspect_roster_file(uploaded_file) -> dict[str, Any]:
    """Read headers and sample rows without creating official student records."""
    payload, filename, _digest, extension = _file_payload(uploaded_file)
    headers, data_rows = _table_from_payload(payload, extension)
    mapping = suggest_column_mapping(headers)
    samples = []
    for values in data_rows[:5]:
        raw = _row_dict(headers, values)
        if not any(raw.values()):
            continue
        samples.append({header: raw.get(_header_key(header), "") for header in headers if cell_to_text(header)})
    return {
        "filename": filename,
        "headers": [header for header in headers if cell_to_text(header)],
        "suggested_mapping": mapping,
        "missing_fields": missing_mapping_fields(mapping),
        "sample_rows": samples,
        "worksheet": "first",
    }


def preview_roster_import(uploaded_file, uploaded_by, mapping: dict[str, Any] | None = None) -> RosterImportBatch:
    """Validate and persist a preview. No official student records are created here."""
    payload, filename, digest, extension = _file_payload(uploaded_file)
    if RosterImportBatch.objects.filter(file_sha256=digest, status=RosterImportStatus.COMMITTED).exists():
        raise RosterImportError("This exact file has already been committed as an official roster import.")
    headers, data_rows = _table_from_payload(payload, extension)
    resolved = _resolve_mapping(mapping, headers)

    prepared: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    valid_count = 0
    rejected_count = 0
    for offset, row_values in enumerate(data_rows, start=2):
        raw = _row_dict(headers, row_values)
        values, errors = _extract_row(raw, resolved, offset)
        if _blank_row(values):
            continue
        student_id = values["student_id"]
        status = RosterRowStatus.VALID
        if student_id and student_id in seen_ids:
            status = RosterRowStatus.DUPLICATE_IN_FILE
            errors.append(f"Row {offset}: Student ID appears more than once in this uploaded file.")
        elif student_id:
            seen_ids.add(student_id)
            if OfficialStudentRecord.objects.filter(student_id__iexact=student_id).exists():
                status = RosterRowStatus.ALREADY_EXISTS
                errors.append(f"Row {offset}: Student ID already exists in the official roster and was not changed.")
        if errors and status == RosterRowStatus.VALID:
            status = RosterRowStatus.INVALID
        if status == RosterRowStatus.VALID:
            valid_count += 1
        else:
            rejected_count += 1
        prepared.append({
            "row_number": offset,
            "student_id": student_id,
            "normalized_data": values,
            "errors": errors,
            "status": status,
        })

    if not prepared:
        raise RosterImportError("No student rows were found below the header row.")

    stored_mapping = {
        **{field: resolved.get(field, "") for field in MAPPING_FIELDS},
        "compose_full_name": bool(resolved.get("compose_full_name")),
    }
    with transaction.atomic():
        batch = RosterImportBatch.objects.create(
            uploaded_by=uploaded_by,
            original_filename=filename[:255],
            file_sha256=digest,
            file_format=extension,
            column_mapping=stored_mapping,
            status=RosterImportStatus.PREVIEWED,
            total_rows=len(prepared),
            valid_rows=valid_count,
            rejected_rows=rejected_count,
        )
        RosterImportRow.objects.bulk_create([
            RosterImportRow(import_batch=batch, **row) for row in prepared
        ])
        record_audit(
            actor=uploaded_by,
            action="roster_import.previewed",
            entity_type="RosterImportBatch",
            object_id=batch.id,
            metadata={"total_rows": batch.total_rows, "valid_rows": batch.valid_rows, "rejected_rows": batch.rejected_rows},
        )
    return batch


def commit_roster_import(batch_id, committed_by) -> RosterImportBatch:
    """Commit only preview-approved rows, rechecking uniqueness at commit time."""
    with transaction.atomic():
        batch = RosterImportBatch.objects.select_for_update().get(pk=batch_id)
        if batch.status != RosterImportStatus.PREVIEWED:
            raise RosterImportError("Only a previewed roster import can be committed.")
        if batch.uploaded_by_id != committed_by.id and not committed_by.is_superuser:
            if getattr(committed_by, "role", None) != "SYSTEM_ADMIN":
                raise RosterImportError("You are not authorized to commit this roster import.")

        rows = list(
            batch.rows.select_for_update()
            .filter(status=RosterRowStatus.VALID)
            .order_by("row_number")
        )
        imported = 0
        for row in rows:
            values = row.normalized_data
            try:
                with transaction.atomic():
                    record = OfficialStudentRecord.objects.create(
                        student_id=values["student_id"],
                        full_name=values["full_name"],
                        gender_value=values["gender_value"],
                        department_value=values["department_value"],
                        batch_value=values["batch_value"],
                        import_batch=batch,
                        source_row_number=row.row_number,
                    )
            except IntegrityError:
                row.status = RosterRowStatus.ALREADY_EXISTS
                row.errors = [*row.errors, f"Row {row.row_number}: Student ID was imported by another operation before commit."]
                row.save(update_fields=["status", "errors"])
                continue

            row.status = RosterRowStatus.IMPORTED
            row.official_record = record
            row.save(update_fields=["status", "official_record"])
            imported += 1

        batch.status = RosterImportStatus.COMMITTED
        batch.imported_rows = imported
        batch.valid_rows = imported
        batch.rejected_rows = batch.rows.exclude(status=RosterRowStatus.IMPORTED).count()
        batch.committed_at = timezone.now()
        batch.save(update_fields=["status", "imported_rows", "valid_rows", "rejected_rows", "committed_at"])
        record_audit(
            actor=committed_by,
            action="roster_import.committed",
            entity_type="RosterImportBatch",
            object_id=batch.id,
            metadata={"imported_rows": batch.imported_rows, "rejected_rows": batch.rejected_rows},
        )
        return batch


def rejected_rows_csv(batch: RosterImportBatch) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([
        "row_number", "student_id", "full_name", "gender", "department", "batch",
        "academic_year", "student_status", "official_email", "status", "errors",
    ])
    rows = batch.rows.exclude(status__in=[RosterRowStatus.VALID, RosterRowStatus.IMPORTED]).order_by("row_number")
    for row in rows:
        data = row.normalized_data or {}
        writer.writerow([
            row.row_number,
            row.student_id,
            data.get("full_name", ""),
            data.get("gender_value", ""),
            data.get("department_value", ""),
            data.get("batch_value", ""),
            data.get("academic_year", ""),
            data.get("student_status", ""),
            data.get("official_email", ""),
            row.status,
            " ".join(row.errors or []),
        ])
    return buffer.getvalue()


def roster_template_workbook() -> bytes:
    """Workbook using the university roster headers, including split name fields."""
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Roster"
    headers = [
        "student_id", "first_name", "father_name", "grandfather_name", "gender",
        "department", "batch", "academic_year", "student_status", "official_email",
    ]
    worksheet.append(headers)
    worksheet.append([
        "MIT/001/22", "Example", "Student", "One", "M",
        "Information Technology", 2024, "2024/2025", "Active", "example.one@adigrat.edu.et",
    ])
    worksheet.append([
        "MIT/002/22", "Example", "Student", "Two", "F",
        "Software Engineering", 2024, "2024/2025", "Active", "example.two@adigrat.edu.et",
    ])
    for column in worksheet.columns:
        column[0].number_format = "@"
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def parse_column_mapping(value: Any) -> dict[str, Any] | None:
    """Parse optional multipart JSON mapping with strict object validation."""
    if value in (None, ""):
        return None
    if isinstance(value, dict):
        mapping = value
    else:
        try:
            mapping = json.loads(str(value))
        except json.JSONDecodeError as exc:
            raise RosterImportError("column_mapping must be valid JSON.") from exc
    if not isinstance(mapping, dict):
        raise RosterImportError("column_mapping must be a JSON object.")
    allowed = set(MAPPING_FIELDS) | {"compose_full_name"}
    unknown = set(mapping) - allowed
    if unknown:
        raise RosterImportError("column_mapping contains unsupported field names.")
    parsed: dict[str, Any] = {}
    for key, raw_value in mapping.items():
        if key == "compose_full_name":
            parsed[key] = bool(raw_value)
        elif isinstance(raw_value, str):
            parsed[key] = normalize_text(raw_value)
        else:
            raise RosterImportError("column_mapping values must be column names.")
    return parsed
