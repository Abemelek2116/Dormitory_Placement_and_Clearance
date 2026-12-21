from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import User, UserRole
from apps.dormitories.models import (
    Bed,
    BlockProctorAssignment,
    DormitoryBlock,
    GenderCategory,
    Room,
)
from apps.placements.models import AcademicYear, AssignmentStatus, BedAssignment, PlacementRule
from apps.students.models import OfficialStudentRecord, RosterImportBatch, StudentProfile


class DormitoryApiTestCase(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(
            username="dorm-admin", password="SafeTestPassword!2026", role=UserRole.SYSTEM_ADMIN
        )
        self.coordinator = User.objects.create_user(
            username="dorm-coordinator", password="SafeTestPassword!2026", role=UserRole.COORDINATOR
        )
        self.proctor_one = User.objects.create_user(
            username="proctor-one", password="SafeTestPassword!2026", role=UserRole.PROCTOR
        )
        self.proctor_two = User.objects.create_user(
            username="proctor-two", password="SafeTestPassword!2026", role=UserRole.PROCTOR
        )
        self.student_user = User.objects.create_user(
            username="student-one", password="SafeTestPassword!2026", role=UserRole.STUDENT
        )
        self.category_a = GenderCategory.objects.create(code="category-a", name="Demonstration category A")
        self.category_b = GenderCategory.objects.create(code="category-b", name="Demonstration category B")
        self.block_one = DormitoryBlock.objects.create(code="DEMO-A", name="Demonstration Block A")
        self.block_one.compatible_gender_categories.add(self.category_a)
        self.block_two = DormitoryBlock.objects.create(code="DEMO-B", name="Demonstration Block B")
        self.block_two.compatible_gender_categories.add(self.category_b)
        self.room_one = Room.objects.create(block=self.block_one, room_number="A-01")
        self.room_two = Room.objects.create(block=self.block_two, room_number="B-01")
        self.bed_one = Bed.objects.create(room=self.room_one, bed_label="Bed 1")
        self.bed_two = Bed.objects.create(room=self.room_two, bed_label="Bed 1")
        BlockProctorAssignment.objects.create(
            block=self.block_one, proctor=self.proctor_one, assigned_by=self.admin
        )
        BlockProctorAssignment.objects.create(
            block=self.block_two, proctor=self.proctor_two, assigned_by=self.admin
        )

    def test_administrator_can_list_and_create_blocks(self):
        self.client.force_authenticate(self.admin)
        response = self.client.get("/api/v1/dormitories/blocks/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 2)

        create_response = self.client.post(
            "/api/v1/dormitories/blocks/",
            {"code": "DEMO-C", "name": "Demonstration Block C", "compatible_gender_category_ids": [str(self.category_a.id)]},
            format="json",
        )
        self.assertEqual(create_response.status_code, 201)
        self.assertTrue(DormitoryBlock.objects.filter(code="DEMO-C").exists())

    def test_administrator_can_create_room_and_individual_bed(self):
        self.client.force_authenticate(self.admin)
        room_response = self.client.post(
            "/api/v1/dormitories/rooms/",
            {"block": str(self.block_one.id), "room_number": "A-02"},
            format="json",
        )
        self.assertEqual(room_response.status_code, 201)
        bed_response = self.client.post(
            "/api/v1/dormitories/beds/",
            {"room": room_response.data["id"], "bed_label": "Bed 2"},
            format="json",
        )
        self.assertEqual(bed_response.status_code, 201)
        self.assertTrue(Bed.objects.filter(room_id=room_response.data["id"], bed_label="Bed 2").exists())

    def test_administrator_cannot_create_bed_under_inactive_room(self):
        self.room_one.is_active = False
        self.room_one.save(update_fields=["is_active"])
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            "/api/v1/dormitories/beds/",
            {"room": str(self.room_one.id), "bed_label": "Bed 99"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Bed.objects.filter(room=self.room_one, bed_label="Bed 99").exists())

    def test_physical_block_room_and_bed_identity_are_protected_by_assignment_history(self):
        from apps.dormitories.models import RosterGenderMapping

        batch = RosterImportBatch.objects.create(
            uploaded_by=self.admin,
            original_filename="identity-roster.csv",
            file_sha256="c" * 64,
            file_format="csv",
            status="COMMITTED",
        )
        official = OfficialStudentRecord.objects.create(
            student_id="DEMO-IDENTITY-1",
            full_name="Fictional Identity Student",
            gender_value="Category A",
            department_value="Demonstration Department",
            batch_value="Demonstration Batch",
            import_batch=batch,
            source_row_number=2,
        )
        StudentProfile.objects.create(user=self.student_user, official_record=official)
        RosterGenderMapping.objects.create(
            roster_value="Category A", category=self.category_a, created_by=self.admin
        )
        year = AcademicYear.objects.create(name="DEMO-IDENTITY-YEAR")
        BedAssignment.objects.create(
            student=self.student_user.student_profile,
            bed=self.bed_one,
            academic_year=year,
            status=AssignmentStatus.ACTIVE,
            assigned_by=self.admin,
        )
        self.client.force_authenticate(self.admin)

        block_response = self.client.patch(
            f"/api/v1/dormitories/blocks/{self.block_one.id}/",
            {"code": "RENAMED-BLOCK"},
            format="json",
        )
        room_response = self.client.patch(
            f"/api/v1/dormitories/rooms/{self.room_one.id}/",
            {"room_number": "RENAMED-ROOM"},
            format="json",
        )
        bed_response = self.client.patch(
            f"/api/v1/dormitories/beds/{self.bed_one.id}/",
            {"bed_label": "RENAMED-BED"},
            format="json",
        )
        self.assertEqual(block_response.status_code, 400)
        self.assertEqual(room_response.status_code, 400)
        self.assertEqual(bed_response.status_code, 400)
        self.block_one.refresh_from_db()
        self.room_one.refresh_from_db()
        self.bed_one.refresh_from_db()
        self.assertEqual(self.block_one.code, "DEMO-A")
        self.assertEqual(self.room_one.room_number, "A-01")
        self.assertEqual(self.bed_one.bed_label, "Bed 1")

    def test_coordinator_can_read_all_blocks_but_cannot_create(self):
        self.client.force_authenticate(self.coordinator)
        response = self.client.get("/api/v1/dormitories/blocks/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 2)
        create_response = self.client.post(
            "/api/v1/dormitories/blocks/",
            {"code": "NO-WRITE", "name": "No Write"},
            format="json",
        )
        self.assertEqual(create_response.status_code, 403)

    def test_proctor_can_only_read_assigned_block_and_descendants(self):
        self.client.force_authenticate(self.proctor_one)
        blocks = self.client.get("/api/v1/dormitories/blocks/")
        self.assertEqual(blocks.status_code, 200)
        self.assertEqual(blocks.data["count"], 1)
        self.assertEqual(blocks.data["results"][0]["code"], "DEMO-A")

        own_block = self.client.get(f"/api/v1/dormitories/blocks/{self.block_one.id}/")
        other_block = self.client.get(f"/api/v1/dormitories/blocks/{self.block_two.id}/")
        own_room = self.client.get(f"/api/v1/dormitories/rooms/{self.room_one.id}/")
        other_room = self.client.get(f"/api/v1/dormitories/rooms/{self.room_two.id}/")
        own_bed = self.client.get(f"/api/v1/dormitories/beds/{self.bed_one.id}/")
        other_bed = self.client.get(f"/api/v1/dormitories/beds/{self.bed_two.id}/")
        rooms = self.client.get("/api/v1/dormitories/rooms/")
        beds = self.client.get("/api/v1/dormitories/beds/")

        self.assertEqual(own_block.status_code, 200)
        self.assertEqual(other_block.status_code, 404)
        self.assertEqual(own_room.status_code, 200)
        self.assertEqual(other_room.status_code, 404)
        self.assertEqual(own_bed.status_code, 200)
        self.assertEqual(other_bed.status_code, 404)
        self.assertEqual(rooms.data["count"], 1)
        self.assertEqual(rooms.data["results"][0]["block_code"], "DEMO-A")
        self.assertEqual(beds.data["count"], 1)
        self.assertEqual(beds.data["results"][0]["block_code"], "DEMO-A")

    def test_student_cannot_read_dormitory_administration_data(self):
        self.client.force_authenticate(self.student_user)
        response = self.client.get("/api/v1/dormitories/blocks/")
        self.assertEqual(response.status_code, 403)

    def test_room_allocation_labels_cannot_invalidate_active_matching_rules(self):
        from apps.dormitories.models import RosterGenderMapping

        batch = RosterImportBatch.objects.create(
            uploaded_by=self.admin,
            original_filename="allocation-rule-roster.csv",
            file_sha256="f" * 64,
            file_format="csv",
            status="COMMITTED",
        )
        official = OfficialStudentRecord.objects.create(
            student_id="DEMO-ROOM-RULE-1",
            full_name="Fictional Room Rule Student",
            gender_value="Room Rule Gender",
            department_value="Demo Department",
            batch_value="Demo Batch",
            import_batch=batch,
            source_row_number=2,
        )
        student = StudentProfile.objects.create(user=self.student_user, official_record=official)
        RosterGenderMapping.objects.create(
            roster_value="Room Rule Gender", category=self.category_a, created_by=self.admin
        )
        self.room_one.batch_label = "Demo Batch"
        self.room_one.department_label = "Demo Department"
        self.room_one.save(update_fields=["batch_label", "department_label", "updated_at"])
        year = AcademicYear.objects.create(name="DEMO ROOM MATCH YEAR")
        PlacementRule.objects.create(
            academic_year=year,
            batch_matching_enabled=True,
            department_matching_enabled=True,
        )
        BedAssignment.objects.create(
            student=student,
            bed=self.bed_one,
            academic_year=year,
            status=AssignmentStatus.ACTIVE,
            assigned_by=self.admin,
        )

        self.client.force_authenticate(self.admin)
        batch_response = self.client.patch(
            f"/api/v1/dormitories/rooms/{self.room_one.id}/",
            {"batch_label": "Different Batch"},
            format="json",
        )
        self.assertEqual(batch_response.status_code, 400)

        department_response = self.client.patch(
            f"/api/v1/dormitories/rooms/{self.room_one.id}/",
            {"department_label": "Different Department"},
            format="json",
        )
        self.assertEqual(department_response.status_code, 400)
        self.room_one.refresh_from_db()
        self.assertEqual(self.room_one.batch_label, "Demo Batch")
        self.assertEqual(self.room_one.department_label, "Demo Department")

    def test_occupancy_is_derived_from_active_bed_assignments(self):
        batch = RosterImportBatch.objects.create(
            uploaded_by=self.admin,
            original_filename="demo-roster.csv",
            file_sha256="a" * 64,
            file_format="csv",
            status="COMMITTED",
        )
        official = OfficialStudentRecord.objects.create(
            student_id="DEMO-0001",
            full_name="Fictional Student One",
            gender_value="Category A",
            department_value="Demonstration Department",
            batch_value="Demonstration Batch",
            import_batch=batch,
            source_row_number=2,
        )
        profile = StudentProfile.objects.create(user=self.student_user, official_record=official)
        year = AcademicYear.objects.create(name="DEMO-2026")
        BedAssignment.objects.create(
            student=profile,
            bed=self.bed_one,
            academic_year=year,
            status=AssignmentStatus.ACTIVE,
            assigned_by=self.admin,
        )

        self.client.force_authenticate(self.admin)
        response = self.client.get("/api/v1/dormitories/blocks/?search=DEMO-A")
        block = response.data["results"][0]
        self.assertEqual(block["bed_count"], 1)
        self.assertEqual(block["occupied_beds"], 1)
        self.assertEqual(block["available_beds"], 0)

    def test_admin_can_assign_and_end_proctor_block_scope(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            "/api/v1/admin/proctor-assignments/",
            {"block": str(self.block_two.id), "proctor": str(self.proctor_one.id), "notes": "Demonstration assignment"},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        assignment_id = response.data["id"]
        end_response = self.client.post(f"/api/v1/admin/proctor-assignments/{assignment_id}/end/", {}, format="json")
        self.assertEqual(end_response.status_code, 200)
        self.assertFalse(end_response.data["is_active"])
        self.assertIsNotNone(end_response.data["ended_at"])

    def test_proctor_cannot_access_assignment_administration(self):
        self.client.force_authenticate(self.proctor_one)
        response = self.client.get("/api/v1/admin/proctor-assignments/")
        self.assertEqual(response.status_code, 403)
