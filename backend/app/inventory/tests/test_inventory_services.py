from django.core.exceptions import ValidationError
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import User, UserRole
from apps.dormitories.models import BlockProctorAssignment, DormitoryBlock, Room, Bed
from apps.inventory.models import DamageType, InventoryItem, IssuedItem, ItemReturn, DamageRecord
from apps.inventory.services import (
    InventoryOperationError,
    inventory_snapshot_for_assignment,
    issue_property,
    record_damage_or_missing,
    return_property,
)
from apps.placements.models import AcademicYear, AssignmentStatus, BedAssignment
from apps.students.models import OfficialStudentRecord, RosterImportBatch, StudentProfile


class InventoryServiceTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="inventory-admin", password="Strong-Password-920!", role=UserRole.SYSTEM_ADMIN
        )
        self.proctor = User.objects.create_user(
            username="inventory-proctor", password="Strong-Password-920!", role=UserRole.PROCTOR
        )
        self.other_proctor = User.objects.create_user(
            username="inventory-other-proctor", password="Strong-Password-920!", role=UserRole.PROCTOR
        )
        self.student_user = User.objects.create_user(
            username="inventory-student", password="Strong-Password-920!", role=UserRole.STUDENT
        )
        batch = RosterImportBatch.objects.create(
            uploaded_by=self.admin, original_filename="inventory-demo.csv", file_sha256="d" * 64,
            file_format="csv", status="COMMITTED", total_rows=1, valid_rows=1, imported_rows=1,
        )
        record = OfficialStudentRecord.objects.create(
            student_id="DEMO-INVENTORY-001", full_name="Fictional Inventory Student",
            gender_value="Demo category", department_value="Demo department", batch_value="Demo batch",
            import_batch=batch, source_row_number=2,
        )
        self.student = StudentProfile.objects.create(user=self.student_user, official_record=record)
        self.year = AcademicYear.objects.create(name="DEMO-INVENTORY-YEAR")
        self.block = DormitoryBlock.objects.create(code="INV-A", name="Inventory Demo Block")
        self.room = Room.objects.create(block=self.block, room_number="101")
        self.bed = Bed.objects.create(room=self.room, bed_label="B1")
        self.assignment = BedAssignment.objects.create(
            student=self.student, bed=self.bed, academic_year=self.year,
            status=AssignmentStatus.ACTIVE, assigned_by=self.admin,
        )
        BlockProctorAssignment.objects.create(block=self.block, proctor=self.proctor, assigned_by=self.admin)
        self.item = InventoryItem.objects.create(
            code="DEMO-KEY", name="Demonstration Key", must_return=True, created_by=self.admin,
        )

    def test_proctor_can_issue_property_in_assigned_block(self):
        issued = issue_property(
            assignment_id=self.assignment.id, item_id=self.item.id, quantity=2,
            condition_at_issue="Good", remarks="Demonstration issue", actor=self.proctor,
        )
        self.assertEqual(issued.quantity, 2)
        self.assertEqual(IssuedItem.objects.count(), 1)

    def test_return_requirement_is_snapshotted_and_catalog_policy_cannot_change_after_issue(self):
        issued = issue_property(
            assignment_id=self.assignment.id, item_id=self.item.id, quantity=1,
            condition_at_issue="Good", remarks="", actor=self.proctor,
        )
        self.assertTrue(issued.must_return_at_issue)
        self.item.must_return = False
        with self.assertRaises(ValidationError):
            self.item.save(update_fields=["must_return", "updated_at"])
        snapshot = inventory_snapshot_for_assignment(self.assignment)
        self.assertTrue(snapshot[0]["must_return"])
        self.assertEqual(snapshot[0]["unaccounted_quantity"], 1)

    def test_proctor_cannot_issue_property_in_unassigned_block(self):
        with self.assertRaises(InventoryOperationError) as captured:
            issue_property(
                assignment_id=self.assignment.id, item_id=self.item.id, quantity=1,
                condition_at_issue="Good", remarks="", actor=self.other_proctor,
            )
        self.assertEqual(captured.exception.code, "BLOCK_SCOPE_DENIED")
        self.assertFalse(IssuedItem.objects.exists())

    def test_partial_returns_are_recorded_and_cannot_exceed_issued_quantity(self):
        issued = issue_property(
            assignment_id=self.assignment.id, item_id=self.item.id, quantity=2,
            condition_at_issue="Good", remarks="", actor=self.proctor,
        )
        returned = return_property(
            issued_item_id=issued.id, quantity=1, condition_on_return="Good",
            remarks="First return", actor=self.proctor,
        )
        self.assertEqual(returned.quantity, 1)
        self.assertEqual(ItemReturn.objects.filter(issued_item=issued).count(), 1)
        with self.assertRaises(InventoryOperationError) as captured:
            return_property(
                issued_item_id=issued.id, quantity=2, condition_on_return="Good",
                remarks="Too many", actor=self.proctor,
            )
        self.assertEqual(captured.exception.code, "RETURN_EXCEEDS_OUTSTANDING")
        self.assertEqual(sum(row.quantity for row in issued.returns.all()), 1)

    def test_damage_quantity_must_be_backed_by_returned_property(self):
        issued = issue_property(
            assignment_id=self.assignment.id, item_id=self.item.id, quantity=1,
            condition_at_issue="Good", remarks="", actor=self.proctor,
        )
        with self.assertRaises(InventoryOperationError) as captured:
            record_damage_or_missing(
                issued_item_id=issued.id, damage_type=DamageType.DAMAGED, quantity=1,
                remarks="Damage is alleged before return.", actor=self.proctor,
            )
        self.assertEqual(captured.exception.code, "DAMAGE_QUANTITY_EXCEEDS_RETURNED")
        return_property(
            issued_item_id=issued.id, quantity=1, condition_on_return="Damaged",
            remarks="Returned for inspection.", actor=self.proctor,
        )
        damage = record_damage_or_missing(
            issued_item_id=issued.id, damage_type=DamageType.DAMAGED, quantity=1,
            remarks="Damage confirmed on return.", actor=self.proctor,
        )
        self.assertEqual(damage.quantity, 1)

    def test_missing_quantity_cannot_exceed_unreturned_quantity(self):
        issued = issue_property(
            assignment_id=self.assignment.id, item_id=self.item.id, quantity=2,
            condition_at_issue="Good", remarks="", actor=self.proctor,
        )
        record_damage_or_missing(
            issued_item_id=issued.id, damage_type=DamageType.MISSING, quantity=1,
            remarks="One key was not returned.", actor=self.proctor,
        )
        with self.assertRaises(InventoryOperationError) as captured:
            record_damage_or_missing(
                issued_item_id=issued.id, damage_type=DamageType.MISSING, quantity=2,
                remarks="Duplicate missing report.", actor=self.proctor,
            )
        self.assertEqual(captured.exception.code, "MISSING_QUANTITY_EXCEEDS_OUTSTANDING")
        self.assertEqual(DamageRecord.objects.filter(issued_item=issued).count(), 1)

    def test_student_issue_api_returns_only_own_records_and_issue_time_policy(self):
        own_issue = issue_property(
            assignment_id=self.assignment.id, item_id=self.item.id, quantity=1,
            condition_at_issue="Good", remarks="Student-visible own issue", actor=self.proctor,
        )
        other_user = User.objects.create_user(
            username="inventory-second-student", password="Strong-Password-920!", role=UserRole.STUDENT
        )
        other_record = OfficialStudentRecord.objects.create(
            student_id="DEMO-INVENTORY-002", full_name="Fictional Second Student",
            gender_value="Demo category", department_value="Demo department", batch_value="Demo batch",
            import_batch=self.student.official_record.import_batch, source_row_number=3,
        )
        other_student = StudentProfile.objects.create(user=other_user, official_record=other_record)
        other_bed = Bed.objects.create(room=self.room, bed_label="B2")
        other_assignment = BedAssignment.objects.create(
            student=other_student, bed=other_bed, academic_year=self.year,
            status=AssignmentStatus.ACTIVE, assigned_by=self.admin,
        )
        issue_property(
            assignment_id=other_assignment.id, item_id=self.item.id, quantity=1,
            condition_at_issue="Good", remarks="Other student's issue", actor=self.proctor,
        )

        client = APIClient()
        client.force_authenticate(user=self.student_user)
        response = client.get("/api/v1/inventory/issues/?page_size=100")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertEqual(response.data["results"][0]["id"], str(own_issue.id))
        self.assertTrue(response.data["results"][0]["must_return_at_issue"])
