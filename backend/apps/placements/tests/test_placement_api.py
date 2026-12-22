from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User, UserRole
from apps.dormitories.models import Bed, BlockProctorAssignment, DormitoryBlock, GenderCategory, RosterGenderMapping, Room
from apps.placements.models import AcademicYear, AssignmentStatus, BedAssignment
from apps.placements.services.placement import create_manual_placement
from apps.students.models import OfficialStudentRecord, RosterImportBatch, StudentProfile


class PlacementApiPermissionTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="api-place-admin", password="Strong-Pass-922!", role=UserRole.SYSTEM_ADMIN)
        self.coordinator = User.objects.create_user(username="api-place-coord", password="Strong-Pass-922!", role=UserRole.COORDINATOR)
        self.proctor = User.objects.create_user(username="api-place-proctor", password="Strong-Pass-922!", role=UserRole.PROCTOR)
        self.student_user = User.objects.create_user(username="api-place-student", password="Strong-Pass-922!", role=UserRole.STUDENT)
        self.other_student_user = User.objects.create_user(username="api-place-other", password="Strong-Pass-922!", role=UserRole.STUDENT)
        batch = RosterImportBatch.objects.create(
            uploaded_by=self.admin,
            original_filename="fictional-api-placement.csv",
            file_sha256="e" * 64,
            file_format="csv",
            status="COMMITTED",
        )
        self.student = self._student(self.student_user, batch, "DEMO-API-001", 2)
        self.other_student = self._student(self.other_student_user, batch, "DEMO-API-002", 3)
        category = GenderCategory.objects.create(code="api-demo", name="API Demo Gender Category")
        RosterGenderMapping.objects.create(roster_value="API Demo Gender", category=category, created_by=self.admin)
        block = DormitoryBlock.objects.create(code="API-PLACE", name="API Placement Block")
        block.compatible_gender_categories.add(category)
        room = Room.objects.create(block=block, room_number="01")
        self.bed_one = Bed.objects.create(room=room, bed_label="01")
        self.bed_two = Bed.objects.create(room=room, bed_label="02")
        self.year = AcademicYear.objects.create(name="API PLACEMENT YEAR")

    def _student(self, user, batch, student_id, source_row):
        record = OfficialStudentRecord.objects.create(
            student_id=student_id,
            full_name=f"Fictional {student_id}",
            gender_value="API Demo Gender",
            department_value="API Department",
            batch_value="API Batch",
            import_batch=batch,
            source_row_number=source_row,
        )
        return StudentProfile.objects.create(user=user, official_record=record)

    def test_only_coordinator_can_create_placement_preview(self):
        self.client.force_authenticate(self.proctor)
        denied = self.client.post("/api/v1/placements/previews/", {"academic_year": str(self.year.id)}, format="json")
        self.assertEqual(denied.status_code, 403)

        self.client.force_authenticate(self.coordinator)
        allowed = self.client.post("/api/v1/placements/previews/", {"academic_year": str(self.year.id)}, format="json")
        self.assertEqual(allowed.status_code, 201)
        self.assertEqual(allowed.data["status"], "PREVIEWED")

    def test_student_placement_endpoint_returns_only_own_records(self):
        create_manual_placement(
            student_id=self.student.id,
            bed_id=self.bed_one.id,
            academic_year_id=self.year.id,
            actor=self.coordinator,
        )
        create_manual_placement(
            student_id=self.other_student.id,
            bed_id=self.bed_two.id,
            academic_year_id=self.year.id,
            actor=self.coordinator,
        )
        self.client.force_authenticate(self.student_user)
        response = self.client.get("/api/v1/placements/my/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["student_id"], self.student.official_record.student_id)

    def test_student_cannot_manually_place_themselves(self):
        self.client.force_authenticate(self.student_user)
        response = self.client.post(
            "/api/v1/placements/manual/",
            {
                "student": str(self.student.id),
                "bed": str(self.bed_one.id),
                "academic_year": str(self.year.id),
            },
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(BedAssignment.objects.filter(student=self.student, status=AssignmentStatus.ACTIVE).exists())

    def test_student_can_request_transfer_only_for_their_own_active_placement(self):
        create_manual_placement(
            student_id=self.student.id,
            bed_id=self.bed_one.id,
            academic_year_id=self.year.id,
            actor=self.coordinator,
        )
        self.client.force_authenticate(self.student_user)
        response = self.client.post(
            "/api/v1/transfers/",
            {
                "academic_year": str(self.year.id),
                "requested_bed": str(self.bed_two.id),
                "reason": "Fictional demonstration transfer request.",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["student_id"], self.student.official_record.student_id)

    def test_proctor_assignment_list_is_limited_to_their_assigned_blocks(self):
        other_block = DormitoryBlock.objects.create(code="API-OTHER", name="Other API Block")
        other_block.compatible_gender_categories.add(
            RosterGenderMapping.objects.get(roster_value="API Demo Gender").category
        )
        other_room = Room.objects.create(block=other_block, room_number="02")
        other_bed = Bed.objects.create(room=other_room, bed_label="01")
        create_manual_placement(
            student_id=self.student.id,
            bed_id=self.bed_one.id,
            academic_year_id=self.year.id,
            actor=self.coordinator,
        )
        create_manual_placement(
            student_id=self.other_student.id,
            bed_id=other_bed.id,
            academic_year_id=self.year.id,
            actor=self.coordinator,
        )
        BlockProctorAssignment.objects.create(
            block=self.bed_one.room.block,
            proctor=self.proctor,
            assigned_by=self.admin,
        )

        self.client.force_authenticate(self.proctor)
        response = self.client.get("/api/v1/placements/assignments/?active=true")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["student_id"], self.student.official_record.student_id)

    def test_coordinator_candidate_list_uses_current_year_active_assignments_only(self):
        prior_year = AcademicYear.objects.create(name="API PLACEMENT PRIOR YEAR")
        # This student has a released historical assignment in the selected year,
        # but a current active assignment in another year. They remain eligible
        # for the selected year because the source requirement is per academic year.
        BedAssignment.objects.create(
            student=self.student,
            bed=self.bed_one,
            academic_year=self.year,
            status=AssignmentStatus.RELEASED,
            assigned_by=self.coordinator,
            released_at=timezone.now(),
        )
        BedAssignment.objects.create(
            student=self.student,
            bed=self.bed_two,
            academic_year=prior_year,
            status=AssignmentStatus.ACTIVE,
            assigned_by=self.coordinator,
        )
        self.client.force_authenticate(self.coordinator)
        response = self.client.get(f"/api/v1/placements/eligible-students/?academic_year={self.year.id}")

        self.assertEqual(response.status_code, 200)
        returned_ids = {row["student_id"] for row in response.data["results"]}
        self.assertIn(self.student.official_record.student_id, returned_ids)

    def test_only_coordinator_can_decide_a_student_transfer(self):
        old_assignment = create_manual_placement(
            student_id=self.student.id,
            bed_id=self.bed_one.id,
            academic_year_id=self.year.id,
            actor=self.coordinator,
        )
        self.client.force_authenticate(self.student_user)
        created = self.client.post(
            "/api/v1/transfers/",
            {
                "academic_year": str(self.year.id),
                "requested_bed": str(self.bed_two.id),
                "reason": "Fictional API permission test.",
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201)
        transfer_id = created.data["id"]

        self.client.force_authenticate(self.admin)
        admin_decision = self.client.post(
            f"/api/v1/transfers/{transfer_id}/decision/",
            {"decision": "APPROVE", "decision_note": "Admin is not the transfer decision role."},
            format="json",
        )
        self.assertEqual(admin_decision.status_code, 403)
        old_assignment.refresh_from_db()
        self.assertEqual(old_assignment.status, AssignmentStatus.ACTIVE)

        self.client.force_authenticate(self.coordinator)
        coordinator_decision = self.client.post(
            f"/api/v1/transfers/{transfer_id}/decision/",
            {"decision": "APPROVE", "decision_note": "Coordinator approves after review."},
            format="json",
        )
        self.assertEqual(coordinator_decision.status_code, 200)
        old_assignment.refresh_from_db()
        self.assertEqual(old_assignment.status, AssignmentStatus.RELEASED)

    def test_proctor_cannot_view_transfer_requests(self):
        self.client.force_authenticate(self.proctor)
        response = self.client.get("/api/v1/transfers/")
        self.assertEqual(response.status_code, 403)
