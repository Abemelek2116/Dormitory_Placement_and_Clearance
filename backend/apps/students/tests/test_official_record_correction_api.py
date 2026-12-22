from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import User, UserRole
from apps.audit.models import AuditLog
from apps.dormitories.models import Bed, DormitoryBlock, GenderCategory, RosterGenderMapping, Room
from apps.placements.models import AcademicYear, AssignmentStatus, BedAssignment
from apps.students.models import OfficialStudentRecord, RosterImportBatch, RosterImportStatus, StudentProfile


class OfficialStudentRecordCorrectionApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(
            username="admin", password="Admin-Strong-Pass-947!", role=UserRole.SYSTEM_ADMIN
        )
        self.student_user = User.objects.create_user(
            username="student", password="Student-Strong-Pass-947!", role=UserRole.STUDENT
        )
        self.import_batch = RosterImportBatch.objects.create(
            uploaded_by=self.admin,
            original_filename="official.csv",
            file_sha256="b" * 64,
            file_format="csv",
            status=RosterImportStatus.COMMITTED,
            total_rows=1,
            valid_rows=1,
            imported_rows=1,
        )
        self.record = OfficialStudentRecord.objects.create(
            student_id="AU-2026-001",
            full_name="Original Name",
            gender_value="ValueA",
            department_value="Information Technology",
            batch_value="2026",
            import_batch=self.import_batch,
            source_row_number=2,
        )

    def test_student_cannot_view_or_correct_official_roster(self):
        self.client.force_authenticate(self.student_user)
        response = self.client.get("/api/v1/admin/official-students/")
        self.assertEqual(response.status_code, 403)
        correction = self.client.patch(
            f"/api/v1/admin/official-students/{self.record.id}/",
            {"full_name": "Changed Name", "correction_reason": "Official registrar correction"},
            format="json",
        )
        self.assertEqual(correction.status_code, 403)
        self.record.refresh_from_db()
        self.assertEqual(self.record.full_name, "Original Name")

    def test_administrator_can_correct_official_fields_with_reason_and_audit(self):
        self.client.force_authenticate(self.admin)
        response = self.client.patch(
            f"/api/v1/admin/official-students/{self.record.id}/",
            {
                "full_name": "Corrected Name",
                "department_value": "Information Technology and Engineering",
                "correction_reason": "Confirmed against the approved registrar list.",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.record.refresh_from_db()
        self.assertEqual(self.record.full_name, "Corrected Name")
        self.assertEqual(self.record.department_value, "Information Technology and Engineering")
        self.assertEqual(self.record.student_id, "AU-2026-001")
        audit = AuditLog.objects.get(action="roster_record.corrected")
        self.assertEqual(audit.actor, self.admin)
        self.assertEqual(audit.metadata["before"]["full_name"], "Original Name")
        self.assertEqual(audit.metadata["after"]["full_name"], "Corrected Name")
        self.assertIn("registrar", audit.metadata["reason"].lower())

    def test_correction_requires_an_explanation(self):
        self.client.force_authenticate(self.admin)
        response = self.client.patch(
            f"/api/v1/admin/official-students/{self.record.id}/",
            {"full_name": "Changed Name"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.record.refresh_from_db()
        self.assertEqual(self.record.full_name, "Original Name")

    def test_roster_gender_correction_cannot_invalidate_an_active_placement(self):
        category = GenderCategory.objects.create(code="correction-category-a", name="Correction Category A")
        RosterGenderMapping.objects.create(
            roster_value="ValueA", category=category, created_by=self.admin
        )
        block = DormitoryBlock.objects.create(code="CORRECTION", name="Correction Demo Block")
        block.compatible_gender_categories.add(category)
        room = Room.objects.create(block=block, room_number="01")
        bed = Bed.objects.create(room=room, bed_label="01")
        student = StudentProfile.objects.create(user=self.student_user, official_record=self.record)
        year = AcademicYear.objects.create(name="CORRECTION DEMO YEAR")
        BedAssignment.objects.create(
            student=student,
            bed=bed,
            academic_year=year,
            status=AssignmentStatus.ACTIVE,
            assigned_by=self.admin,
        )

        self.client.force_authenticate(self.admin)
        response = self.client.patch(
            f"/api/v1/admin/official-students/{self.record.id}/",
            {
                "gender_value": "Unmapped Value",
                "correction_reason": "Registrar confirmed roster correction.",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["code"], "ROSTER_CORRECTION_WOULD_INVALIDATE_PLACEMENT")
        self.record.refresh_from_db()
        self.assertEqual(self.record.gender_value, "ValueA")
