"""One-off verification. Restores the student password hash before exiting."""

from django.db import transaction
from rest_framework.test import APIClient

from apps.accounts.models import User, UserRole
from apps.audit.models import AuditLog
from apps.students.models import OfficialStudentRecord, RegistrationRequest, RegistrationStatus
from apps.students.services.registration import RegistrationWorkflowError, decide_registration_request

STUDENT_ID = "AU2026-001"
REQUEST_ID = "95344b65-a362-4801-9a5e-1edc9a323ab8"
TEMP_PASSWORD = "Temp-Verify-Only-947!"


def main() -> None:
    before_users = User.objects.count()
    before_requests = RegistrationRequest.objects.count()
    before_official = OfficialStudentRecord.objects.count()
    before_audits = AuditLog.objects.count()
    admin = User.objects.filter(role=UserRole.SYSTEM_ADMIN, is_active=True).order_by("username").first()
    if admin is None:
        raise SystemExit("No active system administrator is available.")

    with transaction.atomic():
        temporary = RegistrationRequest.objects.create(
            student_id_submitted="VERIFY-REJECT-TEMP",
            full_name_submitted="Temporary Rejection",
            gender_submitted="Female",
            department_submitted="Information Technology",
            batch_submitted="2024",
            status=RegistrationStatus.PENDING_ACTIVATION,
        )
        rejected = decide_registration_request(
            temporary.id,
            decision="reject",
            reviewer=admin,
            note="Verification rejection. This row is rolled back.",
        )
        if rejected.status != RegistrationStatus.REJECTED or rejected.review_note != "Verification rejection. This row is rolled back.":
            raise SystemExit("Rejection did not persist inside the transaction.")
        try:
            decide_registration_request(temporary.id, decision="approve", reviewer=admin, note="")
            raise SystemExit("A rejected request was activated.")
        except RegistrationWorkflowError as exc:
            print("REJECTED_THEN_APPROVE", str(exc))
        transaction.set_rollback(True)
    if RegistrationRequest.objects.filter(student_id_submitted="VERIFY-REJECT-TEMP").exists():
        raise SystemExit("Temporary rejection row was not rolled back.")
    print("REJECTION_ROLLBACK_OK")

    anonymous = APIClient()
    denied = anonymous.post(
        f"/api/v1/admin/registration-requests/{REQUEST_ID}/decision/",
        {"decision": "approve"},
        format="json",
    )
    print("ANONYMOUS_DECISION", denied.status_code)

    registration = decide_registration_request(
        REQUEST_ID,
        decision="approve",
        reviewer=admin,
        note="Roster match confirmed.",
    )
    registration.user.refresh_from_db()
    registration.refresh_from_db()
    print("ACTIVATED", registration.status, registration.user.is_active, registration.user.role, str(registration.reviewed_by_id) == str(admin.id))
    try:
        decide_registration_request(REQUEST_ID, decision="approve", reviewer=admin, note="again")
        raise SystemExit("Duplicate activation was accepted.")
    except RegistrationWorkflowError as exc:
        print("DUPLICATE_ACTIVATION", str(exc))

    student = User.objects.get(username__iexact=STUDENT_ID)
    original_hash = student.password
    try:
        student.set_password(TEMP_PASSWORD)
        student.save(update_fields=["password", "updated_at"])
        client = APIClient()
        login = client.post(
            "/api/v1/auth/login/",
            {"username": STUDENT_ID, "password": TEMP_PASSWORD},
            format="json",
        )
        print("STUDENT_LOGIN", login.status_code, login.data.get("user", {}).get("role"))
        profile = client.get("/api/v1/students/me/")
        print("STUDENT_PROFILE", profile.status_code, profile.data.get("official_record", {}).get("student_id"))
        staff = client.get("/api/v1/admin/staff/")
        print("STUDENT_ADMIN_DENIED", staff.status_code)
        notifications = client.get("/api/v1/notifications/unread-count/")
        print("STUDENT_NOTIFICATIONS", notifications.status_code)
        logout = client.post("/api/v1/auth/logout/")
        print("STUDENT_LOGOUT", logout.status_code)
        after_logout_profile = client.get("/api/v1/auth/me/")
        after_logout_notes = client.get("/api/v1/notifications/unread-count/")
        print("AFTER_LOGOUT", after_logout_profile.status_code, after_logout_notes.status_code)
    finally:
        student.password = original_hash
        student.save(update_fields=["password", "updated_at"])
        student.refresh_from_db()
        print("PASSWORD_RESTORED", student.password == original_hash, student.is_active)

    print(
        "COUNTS",
        User.objects.count() == before_users,
        RegistrationRequest.objects.count() == before_requests,
        OfficialStudentRecord.objects.count() == before_official,
        AuditLog.objects.count() >= before_audits,
    )
    final = RegistrationRequest.objects.get(pk=REQUEST_ID)
    print("FINAL", final.status, final.user.is_active, final.official_record.student_id, final.official_record.full_name)


if __name__ == "__main__":
    main()
