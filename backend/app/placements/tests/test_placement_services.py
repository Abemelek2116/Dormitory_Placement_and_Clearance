from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from django.db import IntegrityError, close_old_connections
from django.test import TestCase, TransactionTestCase

from apps.accounts.models import User, UserRole
from apps.dormitories.models import Bed, DormitoryBlock, GenderCategory, RosterGenderMapping, Room
from apps.placements.models import (
    AcademicYear,
    AssignmentStatus,
    BedAssignment,
    PlacementResultStatus,
    PlacementRunStatus,
    TransferStatus,
)
from apps.placements.services.placement import (
    PlacementOperationError,
    commit_placement_run,
    create_manual_placement,
    create_placement_preview,
)
from apps.placements.services.rules import update_placement_rules
from apps.placements.services.transfers import create_transfer_request, decide_transfer_request
from apps.students.models import OfficialStudentRecord, RosterImportBatch, StudentProfile


class PlacementServiceTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="placement-admin", password="Strong-Password-920!", role=UserRole.SYSTEM_ADMIN
        )
        self.coordinator = User.objects.create_user(
            username="placement-coordinator", password="Strong-Password-920!", role=UserRole.COORDINATOR
        )
        self.student_users = [
            User.objects.create_user(
                username=f"placement-student-{index}",
                password="Strong-Password-920!",
                role=UserRole.STUDENT,
                is_active=True,
            )
            for index in range(1, 4)
        ]
        self.import_batch = RosterImportBatch.objects.create(
            uploaded_by=self.admin,
            original_filename="fictional-placement-roster.csv",
            file_sha256="c" * 64,
            file_format="csv",
            status="COMMITTED",
            total_rows=3,
            valid_rows=3,
            imported_rows=3,
        )
        self.students = []
        for index, user in enumerate(self.student_users, start=1):
            record = OfficialStudentRecord.objects.create(
                student_id=f"DEMO-PLACE-{index:03}",
                full_name=f"Fictional Student {index}",
                gender_value="Demo Category A",
                department_value="Information Technology",
                batch_value="2026",
                import_batch=self.import_batch,
                source_row_number=index + 1,
            )
            self.students.append(StudentProfile.objects.create(user=user, official_record=record))

        self.category = GenderCategory.objects.create(code="placement-demo-a", name="Placement Demo Category A")
        RosterGenderMapping.objects.create(
            roster_value="Demo Category A",
            category=self.category,
            created_by=self.admin,
        )
        self.block = DormitoryBlock.objects.create(code="PLACEMENT-DEMO", name="Placement Demo Block")
        self.block.compatible_gender_categories.add(self.category)
        self.room = Room.objects.create(
            block=self.block,
            room_number="101",
            batch_label="2026",
            department_label="Information Technology",
        )
        self.beds = [
            Bed.objects.create(room=self.room, bed_label=f"B{index}")
            for index in range(1, 4)
        ]
        self.year = AcademicYear.objects.create(name="DEMONSTRATION YEAR 2026")

    def test_preview_suggests_unique_beds_without_reserving_them(self):
        run = create_placement_preview(academic_year_id=self.year.id, actor=self.coordinator)
        results = list(run.results.order_by("student__official_record__student_id"))

        self.assertEqual(run.status, PlacementRunStatus.PREVIEWED)
        self.assertEqual(run.suggested_count, 3)
        self.assertEqual(len({str(result.suggested_bed_id) for result in results}), 3)
        self.assertFalse(BedAssignment.objects.filter(status=AssignmentStatus.ACTIVE).exists())
        self.assertTrue(all(result.outcome == PlacementResultStatus.SUGGESTED for result in results))

    def test_preview_reports_no_gender_compatible_bed(self):
        self.block.compatible_gender_categories.clear()
        run = create_placement_preview(academic_year_id=self.year.id, actor=self.coordinator)
        result = run.results.first()
        self.assertEqual(result.outcome, PlacementResultStatus.UNPLACED)
        self.assertEqual(result.reason_code, "NO_GENDER_COMPATIBLE_BED")

    def test_commit_rechecks_and_creates_database_assignments(self):
        run = create_placement_preview(academic_year_id=self.year.id, actor=self.coordinator)
        committed = commit_placement_run(run_id=run.id, actor=self.coordinator)

        self.assertEqual(committed.status, PlacementRunStatus.COMMITTED)
        self.assertEqual(committed.assigned_count, 3)
        self.assertEqual(BedAssignment.objects.filter(status=AssignmentStatus.ACTIVE).count(), 3)
        self.assertEqual(committed.results.filter(outcome=PlacementResultStatus.ASSIGNED).count(), 3)

    def test_committed_run_cannot_be_committed_twice(self):
        run = create_placement_preview(academic_year_id=self.year.id, actor=self.coordinator)
        commit_placement_run(run_id=run.id, actor=self.coordinator)
        with self.assertRaises(PlacementOperationError) as captured:
            commit_placement_run(run_id=run.id, actor=self.coordinator)
        self.assertEqual(captured.exception.code, "RUN_NOT_PREVIEWED")
        self.assertEqual(BedAssignment.objects.filter(status=AssignmentStatus.ACTIVE).count(), 3)

    def test_changed_eligibility_configuration_invalidates_preview(self):
        run = create_placement_preview(academic_year_id=self.year.id, actor=self.coordinator)
        self.room.batch_label = "Different Batch"
        self.room.save(update_fields=["batch_label", "updated_at"])
        with self.assertRaises(PlacementOperationError) as captured:
            commit_placement_run(run_id=run.id, actor=self.coordinator)
        self.assertEqual(captured.exception.code, "PLACEMENT_CONFIGURATION_CHANGED")
        self.assertFalse(BedAssignment.objects.filter(status=AssignmentStatus.ACTIVE).exists())

    def test_changed_official_student_roster_invalidates_preview(self):
        run = create_placement_preview(academic_year_id=self.year.id, actor=self.coordinator)
        record = self.students[0].official_record
        record.gender_value = "A corrected but unmapped demonstration value"
        record.save(update_fields=["gender_value", "updated_at"])
        with self.assertRaises(PlacementOperationError) as captured:
            commit_placement_run(run_id=run.id, actor=self.coordinator)
        self.assertEqual(captured.exception.code, "PLACEMENT_CONFIGURATION_CHANGED")
        self.assertFalse(BedAssignment.objects.filter(status=AssignmentStatus.ACTIVE).exists())

    def test_changed_bed_sort_order_invalidates_preview(self):
        run = create_placement_preview(academic_year_id=self.year.id, actor=self.coordinator)
        self.beds[0].bed_label = "Z-99"
        self.beds[0].save(update_fields=["bed_label", "updated_at"])
        with self.assertRaises(PlacementOperationError) as captured:
            commit_placement_run(run_id=run.id, actor=self.coordinator)
        self.assertEqual(captured.exception.code, "PLACEMENT_CONFIGURATION_CHANGED")
        self.assertFalse(BedAssignment.objects.filter(status=AssignmentStatus.ACTIVE).exists())

    def test_batch_and_department_rules_are_enforced_for_manual_placement(self):
        self.room.department_label = ""
        self.room.save(update_fields=["department_label", "updated_at"])
        update_placement_rules(
            academic_year_id=self.year.id,
            actor=self.coordinator,
            batch_matching_enabled=True,
            department_matching_enabled=True,
        )
        with self.assertRaises(PlacementOperationError) as captured:
            create_manual_placement(
                student_id=self.students[0].id,
                bed_id=self.beds[0].id,
                academic_year_id=self.year.id,
                actor=self.coordinator,
            )
        self.assertEqual(captured.exception.code, "NO_DEPARTMENT_MATCHING_BED")

    def test_enabled_batch_matching_fails_closed_for_blank_official_batch(self):
        self.students[0].official_record.batch_value = ""
        self.students[0].official_record.save(update_fields=["batch_value", "updated_at"])
        self.room.batch_label = ""
        self.room.save(update_fields=["batch_label", "updated_at"])
        update_placement_rules(
            academic_year_id=self.year.id,
            actor=self.coordinator,
            batch_matching_enabled=True,
            department_matching_enabled=False,
        )
        with self.assertRaises(PlacementOperationError) as captured:
            create_manual_placement(
                student_id=self.students[0].id,
                bed_id=self.beds[0].id,
                academic_year_id=self.year.id,
                actor=self.coordinator,
            )
        self.assertEqual(captured.exception.code, "NO_BATCH_MATCHING_BED")

    def test_manual_placement_uses_same_gender_and_capacity_rules(self):
        assignment = create_manual_placement(
            student_id=self.students[0].id,
            bed_id=self.beds[0].id,
            academic_year_id=self.year.id,
            actor=self.coordinator,
            remarks="Coordinator-approved demonstration assignment.",
        )
        self.assertEqual(assignment.status, AssignmentStatus.ACTIVE)
        self.assertEqual(assignment.bed_id, self.beds[0].id)
        with self.assertRaises(PlacementOperationError) as captured:
            create_manual_placement(
                student_id=self.students[1].id,
                bed_id=self.beds[0].id,
                academic_year_id=self.year.id,
                actor=self.coordinator,
            )
        self.assertEqual(captured.exception.code, "BED_NOT_AVAILABLE")

    def test_student_cannot_receive_two_active_placements_in_one_academic_year(self):
        create_manual_placement(
            student_id=self.students[0].id,
            bed_id=self.beds[0].id,
            academic_year_id=self.year.id,
            actor=self.coordinator,
        )
        with self.assertRaises(PlacementOperationError) as captured:
            create_manual_placement(
                student_id=self.students[0].id,
                bed_id=self.beds[1].id,
                academic_year_id=self.year.id,
                actor=self.coordinator,
            )
        self.assertEqual(captured.exception.code, "ALREADY_PLACED")
        self.assertEqual(
            BedAssignment.objects.filter(
                student=self.students[0],
                academic_year=self.year,
                status=AssignmentStatus.ACTIVE,
            ).count(),
            1,
        )

    def test_active_physical_bed_cannot_be_reused_in_another_academic_year(self):
        other_year = AcademicYear.objects.create(name="DEMONSTRATION YEAR 2025")
        create_manual_placement(
            student_id=self.students[0].id,
            bed_id=self.beds[0].id,
            academic_year_id=other_year.id,
            actor=self.coordinator,
        )
        with self.assertRaises(PlacementOperationError) as captured:
            create_manual_placement(
                student_id=self.students[1].id,
                bed_id=self.beds[0].id,
                academic_year_id=self.year.id,
                actor=self.coordinator,
            )
        self.assertEqual(captured.exception.code, "BED_NOT_AVAILABLE")

    def test_rule_change_is_rejected_when_it_would_invalidate_active_placement(self):
        self.room.batch_label = "A DIFFERENT BATCH"
        self.room.save(update_fields=["batch_label", "updated_at"])
        create_manual_placement(
            student_id=self.students[0].id,
            bed_id=self.beds[0].id,
            academic_year_id=self.year.id,
            actor=self.coordinator,
        )
        with self.assertRaises(PlacementOperationError) as captured:
            update_placement_rules(
                academic_year_id=self.year.id,
                actor=self.coordinator,
                batch_matching_enabled=True,
                department_matching_enabled=False,
            )
        self.assertEqual(captured.exception.code, "NO_BATCH_MATCHING_BED")
        self.assertFalse(self.year.placement_rule.batch_matching_enabled)

    def test_transfer_approval_releases_old_and_creates_new_assignment(self):
        old_assignment = create_manual_placement(
            student_id=self.students[0].id,
            bed_id=self.beds[0].id,
            academic_year_id=self.year.id,
            actor=self.coordinator,
        )
        transfer = create_transfer_request(
            student=self.students[0],
            academic_year_id=self.year.id,
            requested_bed_id=self.beds[1].id,
            reason="Fictional demonstration transfer request.",
        )
        decided = decide_transfer_request(
            transfer_id=transfer.id,
            actor=self.coordinator,
            decision="APPROVE",
            decision_note="Destination checked and approved.",
        )

        old_assignment.refresh_from_db()
        self.assertEqual(decided.status, TransferStatus.APPROVED)
        self.assertEqual(old_assignment.status, AssignmentStatus.RELEASED)
        self.assertIsNotNone(old_assignment.released_at)
        self.assertEqual(decided.resulting_assignment.bed_id, self.beds[1].id)
        self.assertEqual(
            BedAssignment.objects.filter(student=self.students[0], academic_year=self.year, status=AssignmentStatus.ACTIVE).count(),
            1,
        )

    def test_transfer_rejection_preserves_current_assignment(self):
        old_assignment = create_manual_placement(
            student_id=self.students[0].id,
            bed_id=self.beds[0].id,
            academic_year_id=self.year.id,
            actor=self.coordinator,
        )
        transfer = create_transfer_request(
            student=self.students[0],
            academic_year_id=self.year.id,
            requested_bed_id=self.beds[1].id,
            reason="Fictional transfer rejection test.",
        )
        decided = decide_transfer_request(
            transfer_id=transfer.id,
            actor=self.coordinator,
            decision="REJECT",
            decision_note="No suitable operational reason was provided.",
        )
        old_assignment.refresh_from_db()
        self.assertEqual(decided.status, TransferStatus.REJECTED)
        self.assertEqual(old_assignment.status, AssignmentStatus.ACTIVE)
        self.assertEqual(BedAssignment.objects.filter(student=self.students[0], status=AssignmentStatus.ACTIVE).count(), 1)

    def test_failed_transfer_creation_rolls_back_old_assignment_release(self):
        old_assignment = create_manual_placement(
            student_id=self.students[0].id,
            bed_id=self.beds[0].id,
            academic_year_id=self.year.id,
            actor=self.coordinator,
        )
        transfer = create_transfer_request(
            student=self.students[0],
            academic_year_id=self.year.id,
            requested_bed_id=self.beds[1].id,
            reason="Rollback test.",
        )
        with patch("apps.placements.services.transfers.BedAssignment.objects.create", side_effect=IntegrityError("simulated constraint conflict")):
            with self.assertRaises(PlacementOperationError):
                decide_transfer_request(
                    transfer_id=transfer.id,
                    actor=self.coordinator,
                    decision="APPROVE",
                    decision_note="Attempting transactional approval.",
                )
        old_assignment.refresh_from_db()
        transfer.refresh_from_db()
        self.assertEqual(old_assignment.status, AssignmentStatus.ACTIVE)
        self.assertEqual(transfer.status, TransferStatus.PENDING)


class ConcurrentManualPlacementTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        self.admin = User.objects.create_user(username="concurrency-admin", password="Strong-Password-921!", role=UserRole.SYSTEM_ADMIN)
        self.coordinator_a = User.objects.create_user(username="concurrency-coord-a", password="Strong-Password-921!", role=UserRole.COORDINATOR)
        self.coordinator_b = User.objects.create_user(username="concurrency-coord-b", password="Strong-Password-921!", role=UserRole.COORDINATOR)
        batch = RosterImportBatch.objects.create(
            uploaded_by=self.admin,
            original_filename="fictional-concurrency.csv",
            file_sha256="d" * 64,
            file_format="csv",
            status="COMMITTED",
        )
        self.students = []
        for index in (1, 2):
            user = User.objects.create_user(username=f"concurrency-student-{index}", password="Strong-Password-921!", role=UserRole.STUDENT)
            record = OfficialStudentRecord.objects.create(
                student_id=f"DEMO-CONCURRENT-{index}",
                full_name=f"Concurrent Fictional {index}",
                gender_value="Concurrency Demo",
                department_value="Demo Department",
                batch_value="Demo Batch",
                import_batch=batch,
                source_row_number=index + 1,
            )
            self.students.append(StudentProfile.objects.create(user=user, official_record=record))
        category = GenderCategory.objects.create(code="concurrency-demo", name="Concurrency Demo Category")
        RosterGenderMapping.objects.create(roster_value="Concurrency Demo", category=category, created_by=self.admin)
        block = DormitoryBlock.objects.create(code="CONCURRENT", name="Concurrency Demo Block")
        block.compatible_gender_categories.add(category)
        room = Room.objects.create(block=block, room_number="01")
        self.bed = Bed.objects.create(room=room, bed_label="01")
        self.year = AcademicYear.objects.create(name="CONCURRENT DEMO YEAR")

    def test_two_concurrent_assignments_cannot_claim_the_same_bed(self):
        student_ids = [str(student.id) for student in self.students]
        coordinator_ids = [str(self.coordinator_a.id), str(self.coordinator_b.id)]
        bed_id = str(self.bed.id)
        year_id = str(self.year.id)

        def attempt(index):
            close_old_connections()
            try:
                actor = User.objects.get(pk=coordinator_ids[index])
                try:
                    create_manual_placement(
                        student_id=student_ids[index],
                        bed_id=bed_id,
                        academic_year_id=year_id,
                        actor=actor,
                    )
                    return "ASSIGNED"
                except PlacementOperationError:
                    return "REJECTED"
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(attempt, (0, 1)))

        self.assertCountEqual(results, ["ASSIGNED", "REJECTED"])
        self.assertEqual(BedAssignment.objects.filter(bed=self.bed, status=AssignmentStatus.ACTIVE).count(), 1)
