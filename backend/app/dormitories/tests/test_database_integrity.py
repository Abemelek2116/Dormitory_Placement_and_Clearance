from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User, UserRole
from apps.dormitories.models import Bed, DormitoryBlock, GenderCategory, Room
from apps.placements.models import AcademicYear, AssignmentStatus, BedAssignment
from apps.students.models import OfficialStudentRecord, RosterImportBatch, StudentProfile


class BedAssignmentConstraintTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="integrity-admin", password="SafeTestPassword!2026", role=UserRole.SYSTEM_ADMIN
        )
        self.student_user_one = User.objects.create_user(
            username="integrity-student-one", password="SafeTestPassword!2026", role=UserRole.STUDENT
        )
        self.student_user_two = User.objects.create_user(
            username="integrity-student-two", password="SafeTestPassword!2026", role=UserRole.STUDENT
        )
        batch = RosterImportBatch.objects.create(
            uploaded_by=self.admin,
            original_filename="integrity-roster.csv",
            file_sha256="b" * 64,
            file_format="csv",
            status="COMMITTED",
        )
        self.student_one = StudentProfile.objects.create(
            user=self.student_user_one,
            official_record=OfficialStudentRecord.objects.create(
                student_id="INT-001", full_name="Fictional One", gender_value="Demo A",
                department_value="Demo Department", batch_value="Demo Batch",
                import_batch=batch, source_row_number=2,
            ),
        )
        self.student_two = StudentProfile.objects.create(
            user=self.student_user_two,
            official_record=OfficialStudentRecord.objects.create(
                student_id="INT-002", full_name="Fictional Two", gender_value="Demo A",
                department_value="Demo Department", batch_value="Demo Batch",
                import_batch=batch, source_row_number=3,
            ),
        )
        category = GenderCategory.objects.create(code="integrity-a", name="Integrity category A")
        self.block = DormitoryBlock.objects.create(code="INT-BLOCK", name="Integrity Block")
        self.block.compatible_gender_categories.add(category)
        self.room = Room.objects.create(block=self.block, room_number="01")
        self.bed_one = Bed.objects.create(room=self.room, bed_label="01")
        self.bed_two = Bed.objects.create(room=self.room, bed_label="02")
        self.year = AcademicYear.objects.create(name="INTEGRITY-DEMO-YEAR")

    def test_database_prevents_two_active_assignments_for_same_bed(self):
        BedAssignment.objects.create(
            student=self.student_one, bed=self.bed_one, academic_year=self.year,
            status=AssignmentStatus.ACTIVE, assigned_by=self.admin,
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                BedAssignment.objects.create(
                    student=self.student_two, bed=self.bed_one, academic_year=self.year,
                    status=AssignmentStatus.ACTIVE, assigned_by=self.admin,
                )

    def test_database_prevents_two_active_placements_for_student_in_same_year(self):
        BedAssignment.objects.create(
            student=self.student_one, bed=self.bed_one, academic_year=self.year,
            status=AssignmentStatus.ACTIVE, assigned_by=self.admin,
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                BedAssignment.objects.create(
                    student=self.student_one, bed=self.bed_two, academic_year=self.year,
                    status=AssignmentStatus.ACTIVE, assigned_by=self.admin,
                )

    def test_same_student_can_have_history_across_different_academic_years(self):
        first_year = self.year
        second_year = AcademicYear.objects.create(name="INTEGRITY-DEMO-YEAR-2")
        BedAssignment.objects.create(
            student=self.student_one, bed=self.bed_one, academic_year=first_year,
            status=AssignmentStatus.RELEASED, assigned_by=self.admin,
            released_at=timezone.now(),
        )
        active = BedAssignment.objects.create(
            student=self.student_one, bed=self.bed_two, academic_year=second_year,
            status=AssignmentStatus.ACTIVE, assigned_by=self.admin,
        )
        self.assertEqual(active.status, AssignmentStatus.ACTIVE)
