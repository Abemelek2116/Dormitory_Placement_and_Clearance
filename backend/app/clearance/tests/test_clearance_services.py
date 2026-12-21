from django.contrib.auth.models import Permission
from django.test import TestCase
from rest_framework.test import APIRequestFactory

from apps.accounts.models import User, UserRole
from apps.clearance.models import (
    ClearanceEventType,
    ClearanceInspection,
    ClearancePolicy,
    ClearanceRequest,
    ClearanceStatus,
    PaymentVerificationOutcome,
)
from apps.clearance.api.serializers import ClearanceRequestSerializer
from apps.clearance.services import (
    ClearanceOperationError,
    create_clearance_inspection,
    create_payment_verification,
    decide_clearance,
    submit_clearance_request,
)
from apps.dormitories.models import BlockProctorAssignment, Bed, DormitoryBlock, Room
from apps.inventory.models import DamageRecord, DamageType, InventoryItem
from apps.inventory.services import InventoryOperationError, issue_property, record_damage_or_missing, return_property
from apps.placements.models import AcademicYear, AssignmentStatus, BedAssignment
from apps.students.models import OfficialStudentRecord, RosterImportBatch, StudentProfile


class ClearanceServiceTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="clearance-admin", password="Strong-Password-920!", role=UserRole.SYSTEM_ADMIN
        )
        self.coordinator = User.objects.create_user(
            username="clearance-coordinator", password="Strong-Password-920!", role=UserRole.COORDINATOR
        )
        self.proctor = User.objects.create_user(
            username="clearance-proctor", password="Strong-Password-920!", role=UserRole.PROCTOR
        )
        self.other_proctor = User.objects.create_user(
            username="clearance-other-proctor", password="Strong-Password-920!", role=UserRole.PROCTOR
        )
        self.student_user = User.objects.create_user(
            username="clearance-student", password="Strong-Password-920!", role=UserRole.STUDENT
        )
        batch = RosterImportBatch.objects.create(
            uploaded_by=self.admin, original_filename="clearance-demo.csv", file_sha256="e" * 64,
            file_format="csv", status="COMMITTED", total_rows=1, valid_rows=1, imported_rows=1,
        )
        record = OfficialStudentRecord.objects.create(
            student_id="DEMO-CLEARANCE-001", full_name="Fictional Clearance Student",
            gender_value="Demo category", department_value="Demo department", batch_value="Demo batch",
            import_batch=batch, source_row_number=2,
        )
        self.student = StudentProfile.objects.create(user=self.student_user, official_record=record)
        self.year = AcademicYear.objects.create(name="DEMO-CLEARANCE-YEAR")
        self.block = DormitoryBlock.objects.create(code="CLR-A", name="Clearance Demo Block")
        self.room = Room.objects.create(block=self.block, room_number="201")
        self.bed = Bed.objects.create(room=self.room, bed_label="B1")
        self.assignment = BedAssignment.objects.create(
            student=self.student, bed=self.bed, academic_year=self.year,
            status=AssignmentStatus.ACTIVE, assigned_by=self.admin,
        )
        BlockProctorAssignment.objects.create(block=self.block, proctor=self.proctor, assigned_by=self.admin)
        self.item = InventoryItem.objects.create(
            code="DEMO-MAT", name="Demonstration Mattress", must_return=True, created_by=self.admin,
        )

    def _submit(self):
        return submit_clearance_request(student_user=self.student_user, academic_year_id=self.year.id)

    def _complete_inspection(self, clearance):
        return create_clearance_inspection(
            clearance_id=clearance.id, actor=self.proctor,
            inspection_complete=True, condition_summary="Room and issued property inspected.",
        )

    def test_student_can_submit_clearance_and_resubmit_after_hold(self):
        clearance = self._submit()
        self.assertEqual(clearance.status, ClearanceStatus.SUBMITTED)
        clearance.status = ClearanceStatus.ON_HOLD
        clearance.hold_reason = "Please complete property return."
        clearance.decided_by = self.proctor
        clearance.decided_at = clearance.submitted_at
        clearance.save(update_fields=["status", "hold_reason", "decided_by", "decided_at"])
        resubmitted = self._submit()
        self.assertEqual(resubmitted.id, clearance.id)
        self.assertEqual(resubmitted.status, ClearanceStatus.SUBMITTED)
        self.assertEqual(resubmitted.events.order_by("created_at").last().event_type, ClearanceEventType.RESUBMITTED)

    def test_student_can_request_clearance_for_an_active_placement_in_a_closed_academic_year(self):
        self.year.is_active = False
        self.year.save(update_fields=["is_active"])
        clearance = self._submit()
        self.assertEqual(clearance.status, ClearanceStatus.SUBMITTED)
        self.assertEqual(clearance.assignment_id, self.assignment.id)

    def test_proctor_cannot_inspect_another_blocks_clearance(self):
        clearance = self._submit()
        with self.assertRaises(ClearanceOperationError) as captured:
            create_clearance_inspection(
                clearance_id=clearance.id, actor=self.other_proctor,
                inspection_complete=True, condition_summary="Not authorized.",
            )
        self.assertEqual(captured.exception.code, "BLOCK_SCOPE_DENIED")
        self.assertFalse(ClearanceInspection.objects.filter(clearance=clearance).exists())

    def test_approval_is_blocked_until_returnable_property_is_accounted_for(self):
        clearance = self._submit()
        issue_property(
            assignment_id=self.assignment.id, item_id=self.item.id, quantity=1,
            condition_at_issue="Good", remarks="", actor=self.proctor,
        )
        self._complete_inspection(clearance)
        with self.assertRaises(ClearanceOperationError) as captured:
            decide_clearance(clearance_id=clearance.id, actor=self.proctor, decision="APPROVE")
        self.assertEqual(captured.exception.code, "CLEARANCE_REQUIREMENTS_UNSATISFIED")
        self.assertTrue(any(item["code"] == "PROPERTY_NOT_ACCOUNTED_FOR" for item in captured.exception.blockers))

    def test_policy_can_disable_returnable_item_gate_when_university_confirms(self):
        clearance = self._submit()
        issue_property(
            assignment_id=self.assignment.id, item_id=self.item.id, quantity=1,
            condition_at_issue="Good", remarks="", actor=self.proctor,
        )
        self._complete_inspection(clearance)
        ClearancePolicy.objects.create(
            academic_year=self.year,
            require_returnable_property_returned=False,
            payment_verification_required_for_damage_or_missing=False,
            updated_by=self.admin,
        )
        approved = decide_clearance(clearance_id=clearance.id, actor=self.proctor, decision="APPROVE")
        self.assertEqual(approved.status, ClearanceStatus.APPROVED)

    def test_resubmission_requires_a_fresh_inspection_after_the_resubmitted_at_time(self):
        clearance = self._submit()
        issued = issue_property(
            assignment_id=self.assignment.id, item_id=self.item.id, quantity=1,
            condition_at_issue="Good", remarks="", actor=self.proctor,
        )
        self._complete_inspection(clearance)
        decide_clearance(
            clearance_id=clearance.id, actor=self.proctor, decision="HOLD",
            note="Return the issued mattress before clearance.",
        )
        return_property(
            issued_item_id=issued.id, quantity=1, condition_on_return="Good",
            remarks="Returned after the first inspection.", actor=self.proctor,
        )
        resubmitted = self._submit()
        with self.assertRaises(ClearanceOperationError) as captured:
            decide_clearance(clearance_id=resubmitted.id, actor=self.proctor, decision="APPROVE")
        self.assertTrue(any(item["code"] == "INSPECTION_INCOMPLETE" for item in captured.exception.blockers))
        self._complete_inspection(resubmitted)
        approved = decide_clearance(clearance_id=resubmitted.id, actor=self.proctor, decision="APPROVE")
        self.assertEqual(approved.status, ClearanceStatus.APPROVED)

    def test_property_change_after_inspection_requires_a_fresh_inspection(self):
        clearance = self._submit()
        issued = issue_property(
            assignment_id=self.assignment.id, item_id=self.item.id, quantity=1,
            condition_at_issue="Good", remarks="", actor=self.proctor,
        )
        self._complete_inspection(clearance)
        return_property(
            issued_item_id=issued.id, quantity=1, condition_on_return="Good",
            remarks="Returned after inspection.", actor=self.proctor,
        )
        with self.assertRaises(ClearanceOperationError) as captured:
            decide_clearance(clearance_id=clearance.id, actor=self.proctor, decision="APPROVE")
        self.assertTrue(any(item["code"] == "INSPECTION_OUT_OF_DATE" for item in captured.exception.blockers))
        self._complete_inspection(clearance)
        approved = decide_clearance(clearance_id=clearance.id, actor=self.proctor, decision="APPROVE")
        self.assertEqual(approved.status, ClearanceStatus.APPROVED)

    def test_approval_succeeds_after_property_return_and_complete_inspection(self):
        clearance = self._submit()
        issued = issue_property(
            assignment_id=self.assignment.id, item_id=self.item.id, quantity=1,
            condition_at_issue="Good", remarks="", actor=self.proctor,
        )
        return_property(
            issued_item_id=issued.id, quantity=1, condition_on_return="Good",
            remarks="Returned in good condition.", actor=self.proctor,
        )
        self._complete_inspection(clearance)
        approved = decide_clearance(clearance_id=clearance.id, actor=self.proctor, decision="APPROVE")
        self.assertEqual(approved.status, ClearanceStatus.APPROVED)
        self.assertIsNotNone(approved.approved_at)

    def test_damage_requires_confirmed_policy_and_receipt_permission_when_policy_requires_payment(self):
        clearance = self._submit()
        issued = issue_property(
            assignment_id=self.assignment.id, item_id=self.item.id, quantity=1,
            condition_at_issue="Good", remarks="", actor=self.proctor,
        )
        return_property(
            issued_item_id=issued.id, quantity=1, condition_on_return="Damaged",
            remarks="Mattress returned damaged.", actor=self.proctor,
        )
        damage = record_damage_or_missing(
            issued_item_id=issued.id, damage_type=DamageType.DAMAGED, quantity=1,
            remarks="Mattress returned damaged.", actor=self.proctor,
        )
        self._complete_inspection(clearance)
        policy = ClearancePolicy.objects.create(
            academic_year=self.year,
            payment_verification_required_for_damage_or_missing=None,
            updated_by=self.admin,
        )
        with self.assertRaises(ClearanceOperationError) as unconfirmed:
            decide_clearance(clearance_id=clearance.id, actor=self.proctor, decision="APPROVE")
        self.assertTrue(any(item["code"] == "PAYMENT_POLICY_UNCONFIRMED" for item in unconfirmed.exception.blockers))

        policy.payment_verification_required_for_damage_or_missing = True
        policy.save(update_fields=["payment_verification_required_for_damage_or_missing", "updated_at"])
        with self.assertRaises(ClearanceOperationError) as missing_receipt:
            decide_clearance(clearance_id=clearance.id, actor=self.proctor, decision="APPROVE")
        self.assertTrue(any(item["code"] == "PAYMENT_VERIFICATION_REQUIRED" for item in missing_receipt.exception.blockers))

        with self.assertRaises(ClearanceOperationError) as forbidden:
            create_payment_verification(
                clearance_id=clearance.id, actor=self.proctor, receipt_reference="DEMO-RECEIPT-001",
                outcome=PaymentVerificationOutcome.VERIFIED, damage_record_ids=[damage.id],
            )
        self.assertEqual(forbidden.exception.code, "PAYMENT_VERIFICATION_PERMISSION_REQUIRED")

        permission = Permission.objects.get(codename="verify_payment", content_type__app_label="clearance")
        self.coordinator.user_permissions.add(permission)
        create_payment_verification(
            clearance_id=clearance.id, actor=self.coordinator, receipt_reference="DEMO-RECEIPT-001",
            outcome=PaymentVerificationOutcome.VERIFIED, damage_record_ids=[damage.id],
            remarks="Fictional demonstration receipt checked.",
        )
        factory = APIRequestFactory()
        student_request = factory.get("/api/v1/clearance/requests/")
        student_request.user = self.student_user
        student_data = ClearanceRequestSerializer(clearance, context={"request": student_request}).data
        self.assertEqual(student_data["payment_verifications"], [])
        verifier_request = factory.get("/api/v1/clearance/requests/")
        verifier_request.user = self.coordinator
        verifier_data = ClearanceRequestSerializer(clearance, context={"request": verifier_request}).data
        self.assertEqual(len(verifier_data["payment_verifications"]), 1)
        self.assertEqual(verifier_data["payment_verifications"][0]["receipt_reference"], "DEMO-RECEIPT-001")
        approved = decide_clearance(clearance_id=clearance.id, actor=self.proctor, decision="APPROVE")
        self.assertEqual(approved.status, ClearanceStatus.APPROVED)

    def test_inventory_cannot_be_changed_after_clearance_is_approved(self):
        clearance = self._submit()
        issue_property(
            assignment_id=self.assignment.id, item_id=self.item.id, quantity=1,
            condition_at_issue="Good", remarks="", actor=self.proctor,
        )
        ClearancePolicy.objects.create(
            academic_year=self.year,
            require_returnable_property_returned=False,
            payment_verification_required_for_damage_or_missing=False,
            updated_by=self.admin,
        )
        self._complete_inspection(clearance)
        decide_clearance(clearance_id=clearance.id, actor=self.proctor, decision="APPROVE")
        with self.assertRaises(InventoryOperationError) as captured:
            issue_property(
                assignment_id=self.assignment.id, item_id=self.item.id, quantity=1,
                condition_at_issue="Good", remarks="Late issue attempt.", actor=self.proctor,
            )
        self.assertEqual(captured.exception.code, "CLEARANCE_ALREADY_APPROVED")

        issued = self.assignment.issued_items.first()
        with self.assertRaises(InventoryOperationError) as return_error:
            return_property(
                issued_item_id=issued.id, quantity=1, condition_on_return="Good",
                remarks="Late return attempt.", actor=self.proctor,
            )
        self.assertEqual(return_error.exception.code, "CLEARANCE_ALREADY_APPROVED")
        with self.assertRaises(InventoryOperationError) as damage_error:
            record_damage_or_missing(
                issued_item_id=issued.id, damage_type=DamageType.DAMAGED, quantity=1,
                remarks="Late damage attempt.", actor=self.proctor,
            )
        self.assertEqual(damage_error.exception.code, "CLEARANCE_ALREADY_APPROVED")


    def test_approved_clearance_records_the_exact_policy_snapshot(self):
        clearance = self._submit()
        policy = ClearancePolicy.objects.create(
            academic_year=self.year,
            require_returnable_property_returned=True,
            payment_verification_required_for_damage_or_missing=False,
            release_bed_on_approval=False,
            policy_notes="Fictional demonstration policy approved for this test.",
            updated_by=self.admin,
        )
        self._complete_inspection(clearance)
        approved = decide_clearance(clearance_id=clearance.id, actor=self.proctor, decision="APPROVE")
        event = approved.events.filter(event_type=ClearanceEventType.APPROVED).latest("created_at")
        self.assertEqual(
            event.metadata["policy_snapshot"],
            {
                "require_returnable_property_returned": True,
                "payment_verification_required_for_damage_or_missing": False,
                "release_bed_on_approval": False,
                "policy_notes": policy.policy_notes,
            },
        )

    def test_approval_can_release_bed_only_after_policy_explicitly_confirms_it(self):
        clearance = self._submit()
        self._complete_inspection(clearance)
        ClearancePolicy.objects.create(
            academic_year=self.year,
            release_bed_on_approval=True,
            updated_by=self.admin,
        )
        decide_clearance(clearance_id=clearance.id, actor=self.proctor, decision="APPROVE")
        self.assignment.refresh_from_db()
        self.assertEqual(self.assignment.status, AssignmentStatus.RELEASED)
        self.assertIsNotNone(self.assignment.released_at)
