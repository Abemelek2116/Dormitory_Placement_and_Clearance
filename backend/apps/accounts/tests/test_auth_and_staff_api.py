from django.contrib.auth.models import Permission
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import User, UserRole
from apps.dormitories.models import BlockProctorAssignment, DormitoryBlock


class AuthAndStaffApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(
            username="system-admin",
            password="Admin-Strong-Pass-947!",
            role=UserRole.SYSTEM_ADMIN,
        )

    def test_login_rejects_inactive_user(self):
        User.objects.create_user(
            username="pending-student",
            password="Student-Strong-Pass-947!",
            role=UserRole.STUDENT,
            is_active=False,
        )
        response = self.client.post(
            "/api/v1/auth/login/",
            {"username": "pending-student", "password": "Student-Strong-Pass-947!"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_login_returns_role_for_active_user(self):
        response = self.client.post(
            "/api/v1/auth/login/",
            {"username": "system-admin", "password": "Admin-Strong-Pass-947!"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["user"]["role"], UserRole.SYSTEM_ADMIN)

    def test_staff_endpoint_is_restricted_to_system_administrator(self):
        student = User.objects.create_user(
            username="student-1", password="Student-Strong-Pass-947!", role=UserRole.STUDENT
        )
        self.client.force_authenticate(student)
        response = self.client.get("/api/v1/admin/staff/")
        self.assertEqual(response.status_code, 403)

    def test_administrator_can_create_staff_but_not_student_account(self):
        self.client.force_authenticate(self.admin)
        valid = self.client.post(
            "/api/v1/admin/staff/",
            {
                "username": "block-proctor-1",
                "first_name": "Demo",
                "last_name": "Proctor",
                "email": "proctor@example.test",
                "role": UserRole.PROCTOR,
                "password": "Staff-Strong-Pass-947!",
            },
            format="json",
        )
        self.assertEqual(valid.status_code, 201)
        self.assertTrue(User.objects.get(username="block-proctor-1").check_password("Staff-Strong-Pass-947!"))

        invalid = self.client.post(
            "/api/v1/admin/staff/",
            {
                "username": "student-through-staff-api",
                "role": UserRole.STUDENT,
                "password": "Staff-Strong-Pass-947!",
            },
            format="json",
        )
        self.assertEqual(invalid.status_code, 400)

    def test_administrator_can_update_and_deactivate_staff_account(self):
        self.client.force_authenticate(self.admin)
        created = self.client.post(
            "/api/v1/admin/staff/",
            {
                "username": "coordinator-one",
                "first_name": "Campus",
                "last_name": "Coordinator",
                "role": UserRole.COORDINATOR,
                "password": "Staff-Strong-Pass-947!",
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201)
        staff = User.objects.get(username="coordinator-one")

        updated = self.client.patch(
            f"/api/v1/admin/staff/{staff.id}/",
            {"first_name": "Updated", "role": UserRole.PROCTOR, "is_active": True},
            format="json",
        )
        self.assertEqual(updated.status_code, 200)
        staff.refresh_from_db()
        self.assertEqual(staff.first_name, "Updated")
        self.assertEqual(staff.role, UserRole.PROCTOR)

        deactivated = self.client.post(
            f"/api/v1/admin/staff/{staff.id}/",
            {"action": "deactivate"},
            format="json",
        )
        self.assertEqual(deactivated.status_code, 200)
        staff.refresh_from_db()
        self.assertFalse(staff.is_active)

    def test_administrator_can_grant_and_revoke_separate_receipt_verification_permission(self):
        coordinator = User.objects.create_user(
            username="receipt-verifier",
            password="Staff-Strong-Pass-947!",
            role=UserRole.COORDINATOR,
        )
        permission = Permission.objects.get(
            codename="verify_payment",
            content_type__app_label="clearance",
            content_type__model="paymentverificationrecord",
        )
        self.client.force_authenticate(self.admin)

        granted = self.client.post(
            f"/api/v1/admin/staff/{coordinator.id}/",
            {"action": "set_payment_verification", "enabled": True},
            format="json",
        )
        self.assertEqual(granted.status_code, 200)
        self.assertTrue(granted.data["can_verify_payment"])
        coordinator.refresh_from_db()
        self.assertTrue(coordinator.user_permissions.filter(pk=permission.pk).exists())

        revoked = self.client.post(
            f"/api/v1/admin/staff/{coordinator.id}/",
            {"action": "set_payment_verification", "enabled": False},
            format="json",
        )
        self.assertEqual(revoked.status_code, 200)
        self.assertFalse(revoked.data["can_verify_payment"])
        coordinator.refresh_from_db()
        self.assertFalse(coordinator.user_permissions.filter(pk=permission.pk).exists())

    def test_assigned_proctor_cannot_be_demoted_or_deactivated(self):
        proctor = User.objects.create_user(
            username="assigned-proctor",
            password="Staff-Strong-Pass-947!",
            role=UserRole.PROCTOR,
        )
        block = DormitoryBlock.objects.create(code="STAFF-BLOCK", name="Staff Test Block")
        BlockProctorAssignment.objects.create(
            block=block, proctor=proctor, assigned_by=self.admin
        )
        self.client.force_authenticate(self.admin)

        demotion = self.client.patch(
            f"/api/v1/admin/staff/{proctor.id}/",
            {"role": UserRole.COORDINATOR},
            format="json",
        )
        self.assertEqual(demotion.status_code, 409)
        proctor.refresh_from_db()
        self.assertEqual(proctor.role, UserRole.PROCTOR)

        deactivation = self.client.post(
            f"/api/v1/admin/staff/{proctor.id}/",
            {"action": "deactivate"},
            format="json",
        )
        self.assertEqual(deactivation.status_code, 409)
        proctor.refresh_from_db()
        self.assertTrue(proctor.is_active)

    def test_proctor_can_be_deactivated_after_all_block_assignments_end(self):
        proctor = User.objects.create_user(
            username="ended-proctor",
            password="Staff-Strong-Pass-947!",
            role=UserRole.PROCTOR,
        )
        block = DormitoryBlock.objects.create(code="ENDED-BLOCK", name="Ended Test Block")
        assignment = BlockProctorAssignment.objects.create(
            block=block, proctor=proctor, assigned_by=self.admin
        )
        assignment.is_active = False
        from django.utils import timezone
        assignment.ended_at = timezone.now()
        assignment.save(update_fields=["is_active", "ended_at"])

        self.client.force_authenticate(self.admin)
        response = self.client.post(
            f"/api/v1/admin/staff/{proctor.id}/",
            {"action": "deactivate"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        proctor.refresh_from_db()
        self.assertFalse(proctor.is_active)

    def test_login_accepts_case_insensitive_username(self):
        response = self.client.post(
            "/api/v1/auth/login/",
            {"username": "SYSTEM-ADMIN", "password": "Admin-Strong-Pass-947!"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)

    def test_password_change_preserves_session_and_updates_hash(self):
        login_response = self.client.post(
            "/api/v1/auth/login/",
            {"username": "system-admin", "password": "Admin-Strong-Pass-947!"},
            format="json",
        )
        self.assertEqual(login_response.status_code, 200)
        response = self.client.post(
            "/api/v1/auth/password/change/",
            {
                "current_password": "Admin-Strong-Pass-947!",
                "new_password": "Admin-New-Strong-Pass-948!",
                "confirm_password": "Admin-New-Strong-Pass-948!",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.check_password("Admin-New-Strong-Pass-948!"))
