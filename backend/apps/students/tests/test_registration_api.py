from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import User, UserRole
from apps.students.models import (
    OfficialStudentRecord,
    RegistrationRequest,
    RegistrationStatus,
    RosterImportBatch,
    RosterImportStatus,
    StudentProfile,
)


class StudentRegistrationApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(
            username="admin", password="Admin-Strong-Pass-947!", role=UserRole.SYSTEM_ADMIN
        )
        self.batch = RosterImportBatch.objects.create(
            uploaded_by=self.admin,
            original_filename="demo-roster.csv",
            file_sha256="a" * 64,
            file_format="csv",
            status=RosterImportStatus.COMMITTED,
            total_rows=1,
            valid_rows=1,
            imported_rows=1,
        )
        self.record = OfficialStudentRecord.objects.create(
            student_id="AU-2026-001",
            full_name="Demo Student",
            gender_value="RosterValueA",
            department_value="Information Technology",
            batch_value="2026",
            import_batch=self.batch,
            source_row_number=2,
        )

    def registration_payload(self, **updates):
        payload = {
            "student_id": "AU-2026-001",
            "full_name": "Demo Student",
            "gender": "RosterValueA",
            "department": "Information Technology",
            "batch": "2026",
            "password": "Student-Strong-Pass-947!",
            "confirm_password": "Student-Strong-Pass-947!",
        }
        payload.update(updates)
        return payload

    def test_matching_student_creates_inactive_account(self):
        response = self.client.post(
            "/api/v1/registration/", self.registration_payload(), format="json"
        )
        self.assertEqual(response.status_code, 202)
        user = User.objects.get(username="AU-2026-001")
        self.assertFalse(user.is_active)
        self.assertTrue(user.check_password("Student-Strong-Pass-947!"))
        self.assertEqual(user.role, UserRole.STUDENT)
        self.assertTrue(StudentProfile.objects.filter(user=user, official_record=self.record).exists())
        registration = RegistrationRequest.objects.get(user=user)
        self.assertEqual(registration.status, RegistrationStatus.PENDING_ACTIVATION)
        self.assertNotIn("password", [field.name for field in registration._meta.fields])

    def test_mismatch_creates_restricted_exception_without_account(self):
        response = self.client.post(
            "/api/v1/registration/",
            self.registration_payload(full_name="Not the official name"),
            format="json",
        )
        self.assertEqual(response.status_code, 202)
        self.assertFalse(User.objects.filter(username="AU-2026-001").exists())
        registration = RegistrationRequest.objects.get(student_id_submitted="AU-2026-001")
        self.assertEqual(registration.status, RegistrationStatus.NEEDS_REVIEW)
        self.assertIsNone(registration.user_id)


    def test_public_status_does_not_reveal_roster_match_before_review(self):
        response = self.client.post(
            "/api/v1/registration/", self.registration_payload(), format="json"
        )
        status_response = self.client.get(
            f"/api/v1/registration/status/{response.data['reference']}/"
        )
        self.assertEqual(status_response.status_code, 200)
        self.assertEqual(status_response.data["status"], "UNDER_REVIEW")
        self.assertNotIn("PENDING_ACTIVATION", status_response.data["message"])

    def test_administrator_can_activate_matched_registration(self):
        response = self.client.post(
            "/api/v1/registration/", self.registration_payload(), format="json"
        )
        registration = RegistrationRequest.objects.get(public_reference=response.data["reference"])
        self.client.force_authenticate(self.admin)
        decision = self.client.post(
            f"/api/v1/admin/registration-requests/{registration.id}/decision/",
            {"decision": "approve", "note": "Roster match reviewed."},
            format="json",
        )
        self.assertEqual(decision.status_code, 200)
        registration.user.refresh_from_db()
        self.assertTrue(registration.user.is_active)
        self.assertEqual(registration.status, RegistrationStatus.APPROVED)


    def test_rejected_matched_student_can_submit_again_without_duplicate_profile(self):
        first = self.client.post(
            "/api/v1/registration/", self.registration_payload(), format="json"
        )
        first_request = RegistrationRequest.objects.get(public_reference=first.data["reference"])
        user = first_request.user

        self.client.force_authenticate(self.admin)
        rejected = self.client.post(
            f"/api/v1/admin/registration-requests/{first_request.id}/decision/",
            {"decision": "reject", "note": "Please verify your registration details."},
            format="json",
        )
        self.assertEqual(rejected.status_code, 200)
        user.refresh_from_db()
        self.assertFalse(user.is_active)

        self.client.force_authenticate(user=None)
        second = self.client.post(
            "/api/v1/registration/",
            self.registration_payload(password="Student-New-Strong-Pass-948!", confirm_password="Student-New-Strong-Pass-948!"),
            format="json",
        )
        self.assertEqual(second.status_code, 202)
        second_request = RegistrationRequest.objects.get(public_reference=second.data["reference"])
        self.assertEqual(second_request.user_id, user.id)
        self.assertEqual(RegistrationRequest.objects.filter(user=user).count(), 2)
        self.assertEqual(StudentProfile.objects.filter(user=user).count(), 1)
        user.refresh_from_db()
        self.assertTrue(user.check_password("Student-New-Strong-Pass-948!"))

    def test_corrected_roster_allows_new_registration_and_preserves_old_exception(self):
        first = self.client.post(
            "/api/v1/registration/",
            self.registration_payload(full_name="Old incorrect name"),
            format="json",
        )
        old_request = RegistrationRequest.objects.get(public_reference=first.data["reference"])
        self.assertEqual(old_request.status, RegistrationStatus.NEEDS_REVIEW)

        # An authorized roster re-import/correction updates the official source record.
        self.record.full_name = "New official name"
        self.record.save(update_fields=["full_name", "updated_at"])
        second = self.client.post(
            "/api/v1/registration/",
            self.registration_payload(full_name="New official name"),
            format="json",
        )
        self.assertEqual(second.status_code, 202)
        old_request.refresh_from_db()
        self.assertEqual(old_request.status, RegistrationStatus.SUPERSEDED)
        new_request = RegistrationRequest.objects.get(public_reference=second.data["reference"])
        self.assertEqual(new_request.status, RegistrationStatus.PENDING_ACTIVATION)
        self.assertEqual(new_request.user.role, UserRole.STUDENT)
        self.assertFalse(new_request.user.is_active)
        self.assertEqual(StudentProfile.objects.filter(user=new_request.user).count(), 1)

    def test_unmatched_exception_cannot_be_approved(self):
        response = self.client.post(
            "/api/v1/registration/",
            self.registration_payload(department="Incorrect department"),
            format="json",
        )
        registration = RegistrationRequest.objects.get(public_reference=response.data["reference"])
        self.client.force_authenticate(self.admin)
        decision = self.client.post(
            f"/api/v1/admin/registration-requests/{registration.id}/decision/",
            {"decision": "approve"},
            format="json",
        )
        self.assertEqual(decision.status_code, 409)
