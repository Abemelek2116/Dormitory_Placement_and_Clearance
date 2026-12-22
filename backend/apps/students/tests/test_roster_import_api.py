import io

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from openpyxl import Workbook
from rest_framework.test import APIClient

from apps.accounts.models import User, UserRole
from apps.students.models import OfficialStudentRecord, RosterImportStatus


class RosterImportApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(
            username="admin", password="Admin-Strong-Pass-947!", role=UserRole.SYSTEM_ADMIN
        )
        self.client.force_authenticate(self.admin)

    def test_preview_does_not_create_official_records_until_commit(self):
        data = (
            "student_id,full_name,gender,department,batch\n"
            "AU-001,Demo One,ValueA,Information Technology,2026\n"
            "AU-002,Demo Two,ValueB,Computer Science,2026\n"
        ).encode("utf-8")
        upload = SimpleUploadedFile("roster.csv", data, content_type="text/csv")
        preview = self.client.post("/api/v1/admin/roster-imports/", {"file": upload}, format="multipart")
        self.assertEqual(preview.status_code, 201)
        self.assertEqual(preview.data["valid_rows"], 2)
        self.assertEqual(OfficialStudentRecord.objects.count(), 0)

        commit = self.client.post(
            f"/api/v1/admin/roster-imports/{preview.data['id']}/commit/", {}, format="json"
        )
        self.assertEqual(commit.status_code, 200)
        self.assertEqual(commit.data["status"], RosterImportStatus.COMMITTED)
        self.assertEqual(commit.data["imported_rows"], 2)
        self.assertEqual(OfficialStudentRecord.objects.count(), 2)

    def test_duplicate_student_id_in_file_is_flagged(self):
        data = (
            "student_id,full_name,gender,department,batch\n"
            "AU-001,Demo One,ValueA,Information Technology,2026\n"
            "AU-001,Demo One Duplicate,ValueA,Information Technology,2026\n"
        ).encode("utf-8")
        upload = SimpleUploadedFile("duplicates.csv", data, content_type="text/csv")
        response = self.client.post("/api/v1/admin/roster-imports/", {"file": upload}, format="multipart")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["valid_rows"], 1)
        self.assertEqual(response.data["rejected_rows"], 1)

    def workbook(self, headers, rows, name="roster.xlsx"):
        workbook = Workbook()
        worksheet = workbook.active
        worksheet.append(headers)
        for row in rows:
            worksheet.append(list(row))
        buffer = io.BytesIO()
        workbook.save(buffer)
        return SimpleUploadedFile(
            name,
            buffer.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    def commit_upload(self, upload):
        preview = self.client.post("/api/v1/admin/roster-imports/", {"file": upload}, format="multipart")
        self.assertEqual(preview.status_code, 201, preview.data)
        commit = self.client.post(
            f"/api/v1/admin/roster-imports/{preview.data['id']}/commit/",
            {},
            format="json",
        )
        self.assertEqual(commit.status_code, 200, commit.data)
        return preview, commit

    def test_split_name_columns_are_combined_and_normalized(self):
        upload = self.workbook(
            ["student_id", "first_name", "father_name", "grandfather_name", "gender", "department", "batch", "academic_year", "student_status", "official_email"],
            [("MIT/001/22", "Example", "Student", "One", "M", "Information Technology", 2024.0, "2024/2025", "Active", "example.one@adigrat.edu.et")],
        )
        inspection = self.client.post("/api/v1/admin/roster-imports/inspect/", {"file": upload}, format="multipart")
        self.assertEqual(inspection.status_code, 200, inspection.data)
        self.assertEqual(inspection.data["missing_fields"], [])
        self.assertTrue(inspection.data["suggested_mapping"]["compose_full_name"])
        upload.seek(0)
        preview, commit = self.commit_upload(upload)
        self.assertEqual(commit.data["imported_rows"], 1)
        record = OfficialStudentRecord.objects.get(student_id="MIT/001/22")
        self.assertEqual(record.full_name, "Example Student One")
        self.assertEqual(record.gender_value, "Male")
        self.assertEqual(record.batch_value, "2024")
        self.assertEqual(record.department_value, "Information Technology")
        self.assertFalse(User.objects.filter(username="MIT/001/22").exists())
        stored = preview.data["preview_rows"][0]["normalized_data"]
        self.assertEqual(stored["academic_year"], "2024/2025")
        self.assertEqual(stored["student_status"], "Active")
        self.assertEqual(stored["official_email"], "example.one@adigrat.edu.et")

    def test_student_name_header_and_spaced_headers_are_recognized(self):
        upload = self.workbook(
            [" Student ID ", "Student Name", " Sex ", "Department", " Batch "],
            [("AU-010", "Hana Bekele", "F", "Software Engineering", "2022")],
        )
        preview, commit = self.commit_upload(upload)
        self.assertEqual(preview.data["valid_rows"], 1)
        record = OfficialStudentRecord.objects.get(student_id="AU-010")
        self.assertEqual(record.full_name, "Hana Bekele")
        self.assertEqual(record.gender_value, "Female")
        self.assertEqual(record.batch_value, "2022")
        self.assertEqual(commit.data["imported_rows"], 1)

    def test_missing_name_columns_are_rejected_with_an_explicit_error(self):
        upload = self.workbook(
            ["student_id", "gender", "department", "batch"],
            [("AU-011", "M", "Law", "2023")],
        )
        response = self.client.post("/api/v1/admin/roster-imports/", {"file": upload}, format="multipart")
        self.assertEqual(response.status_code, 400)
        self.assertIn("full_name", response.data["detail"])
        self.assertEqual(OfficialStudentRecord.objects.count(), 0)

    def test_incomplete_duplicate_and_invalid_rows_are_reported_by_row_number(self):
        upload = self.workbook(
            ["student_id", "full_name", "gender", "department", "batch", "student_status"],
            [
                ("AU-012", "Valid Student", "Male", "Law", 2024, "Active"),
                ("AU-012", "Duplicate Student", "Male", "Law", 2024, "Active"),
                ("", "", "Male", "Law", 2024, "Active"),
                ("AU-013", "Bad Status", "Male", "Law", 2024, "Not A Status"),
                ("AU-014", "Bad Gender", "12", "Law", 2024, "Active"),
                ("", "", "", "", "", ""),
            ],
        )
        preview, commit = self.commit_upload(upload)
        self.assertEqual(preview.data["valid_rows"], 1)
        self.assertEqual(preview.data["rejected_rows"], 4)
        messages = " ".join(" ".join(row["errors"]) for row in preview.data["preview_rows"])
        self.assertIn("Row 3:", messages)
        self.assertIn("Row 4:", messages)
        self.assertIn("Row 5:", messages)
        self.assertIn("Row 6:", messages)
        self.assertEqual(commit.data["imported_rows"], 1)
        self.assertTrue(OfficialStudentRecord.objects.filter(student_id="AU-012").exists())
        self.assertFalse(OfficialStudentRecord.objects.filter(student_id="AU-013").exists())
        rejected = self.client.get(f"/api/v1/admin/roster-imports/{preview.data['id']}/rejected/")
        self.assertEqual(rejected.status_code, 200)
        self.assertIn("AU-013", rejected.content.decode())

    def test_importing_an_existing_student_does_not_duplicate_or_overwrite(self):
        first = self.workbook(
            ["student_id", "full_name", "gender", "department", "batch"],
            [("AU-015", "Original Name", "M", "Medicine", "2021")],
            name="first.xlsx",
        )
        self.commit_upload(first)
        second = self.workbook(
            ["student_id", "full_name", "gender", "department", "batch"],
            [("AU-015", "Changed Name", "F", "Law", "2025")],
            name="second.xlsx",
        )
        preview = self.client.post("/api/v1/admin/roster-imports/", {"file": second}, format="multipart")
        self.assertEqual(preview.status_code, 201, preview.data)
        self.assertEqual(preview.data["valid_rows"], 0)
        self.assertEqual(preview.data["rejected_rows"], 1)
        self.assertEqual(preview.data["preview_rows"][0]["status"], "ALREADY_EXISTS")
        commit = self.client.post(f"/api/v1/admin/roster-imports/{preview.data['id']}/commit/", {}, format="json")
        self.assertEqual(commit.status_code, 200, commit.data)
        self.assertEqual(commit.data["imported_rows"], 0)
        record = OfficialStudentRecord.objects.get(student_id="AU-015")
        self.assertEqual(record.full_name, "Original Name")
        self.assertEqual(record.gender_value, "Male")
        self.assertEqual(OfficialStudentRecord.objects.filter(student_id="AU-015").count(), 1)

    def test_csv_gender_and_numeric_batch_text_are_normalized(self):
        data = (
            "student_id,full_name,gender,department,batch\n"
            "AU-016,Csv Student,F,Accounting,2024.0\n"
        ).encode("utf-8")
        upload = SimpleUploadedFile("roster.csv", data, content_type="text/csv")
        _preview, commit = self.commit_upload(upload)
        record = OfficialStudentRecord.objects.get(student_id="AU-016")
        self.assertEqual(record.gender_value, "Female")
        self.assertEqual(record.batch_value, "2024")
        self.assertEqual(commit.data["imported_rows"], 1)
