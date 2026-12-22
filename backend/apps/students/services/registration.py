"""Roster-matched self-registration and administrator activation workflow."""

from __future__ import annotations

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.models import User, UserRole
from apps.audit.services import record_audit
from apps.students.models import (
    OfficialStudentRecord,
    RegistrationRequest,
    RegistrationStatus,
    StudentProfile,
)
from apps.students.services.roster_import import comparison_key, normalize_student_id


class RegistrationWorkflowError(ValueError):
    """A safe registration workflow error."""


def _request_defaults(data: dict) -> dict:
    return {
        "student_id_submitted": normalize_student_id(data.get("student_id")),
        "full_name_submitted": str(data.get("full_name", "")).strip(),
        "gender_submitted": str(data.get("gender", "")).strip(),
        "department_submitted": str(data.get("department", "")).strip(),
        "batch_submitted": str(data.get("batch", "")).strip(),
    }


def _same_as_official(data: dict, record: OfficialStudentRecord) -> bool:
    comparisons = (
        (data.get("full_name"), record.full_name),
        (data.get("gender"), record.gender_value),
        (data.get("department"), record.department_value),
        (data.get("batch"), record.batch_value),
    )
    return all(comparison_key(submitted) == comparison_key(authoritative) for submitted, authoritative in comparisons)


def submit_student_registration(data: dict) -> RegistrationRequest:
    """Create an inactive account only after exact roster-field matching.

    For unmatched or conflicting attempts, save a restricted exception without saving
    the submitted password or creating an account. The public response is identical
    for both outcomes so the endpoint does not confirm whether a student ID exists.
    """
    request_values = _request_defaults(data)
    student_id = request_values["student_id_submitted"]
    if not student_id:
        raise RegistrationWorkflowError("Student ID is required.")

    with transaction.atomic():
        previous = RegistrationRequest.objects.select_for_update().filter(
            student_id_submitted__iexact=student_id,
            status__in=[RegistrationStatus.PENDING_ACTIVATION, RegistrationStatus.NEEDS_REVIEW],
        ).first()
        if previous and previous.status == RegistrationStatus.PENDING_ACTIVATION:
            # Do not create parallel pending accounts/requests for the same student.
            return previous

        record = (
            OfficialStudentRecord.objects.select_for_update()
            .filter(student_id__iexact=student_id)
            .first()
        )

        if record is None:
            if previous:
                return previous
            registration = RegistrationRequest.objects.create(
                **request_values,
                status=RegistrationStatus.NEEDS_REVIEW,
                internal_reason="NO_OFFICIAL_ROSTER_MATCH",
            )
            record_audit(actor=None, action="student.registration_submitted", entity_type="RegistrationRequest", object_id=registration.id, metadata={"status": registration.status})
            return registration

        if not _same_as_official(data, record):
            # An earlier exception remains open until the submitted data genuinely
            # matches the authoritative roster. Repeated mismatches reuse its reference.
            if previous:
                return previous
            registration = RegistrationRequest.objects.create(
                **request_values,
                official_record=record,
                status=RegistrationStatus.NEEDS_REVIEW,
                internal_reason="SUBMITTED_FIELDS_DO_NOT_MATCH_ROSTER",
            )
            record_audit(actor=None, action="student.registration_submitted", entity_type="RegistrationRequest", object_id=registration.id, metadata={"status": registration.status})
            return registration

        if previous and previous.status == RegistrationStatus.NEEDS_REVIEW:
            # The official roster was corrected and the new submission now matches.
            # Preserve the earlier exception while freeing the unique open-request slot.
            previous.status = RegistrationStatus.SUPERSEDED
            previous.reviewed_at = timezone.now()
            previous.review_note = "Superseded by a new submission after official roster correction."
            previous.save(update_fields=["status", "reviewed_at", "review_note"])
            record_audit(
                actor=None,
                action="student.registration_superseded",
                entity_type="RegistrationRequest",
                object_id=previous.id,
                metadata={"status": previous.status},
            )

        existing_profile = (
            StudentProfile.objects.select_for_update()
            .select_related("user")
            .filter(official_record=record)
            .first()
        )
        existing_username_user = (
            User.objects.select_for_update()
            .filter(username__iexact=record.student_id)
            .first()
        )

        reuse_existing_user = False
        if existing_profile and existing_profile.user.role == UserRole.STUDENT:
            user = existing_profile.user
            if user.is_active:
                registration = RegistrationRequest.objects.create(
                    **request_values,
                    official_record=record,
                    status=RegistrationStatus.NEEDS_REVIEW,
                    internal_reason="ACCOUNT_ALREADY_ACTIVE",
                )
                record_audit(actor=None, action="student.registration_submitted", entity_type="RegistrationRequest", object_id=registration.id, metadata={"status": registration.status})
                return registration
            # Rejected/inactive accounts may submit again after correcting their
            # information. Preserve the old request and create a new request event.
            reuse_existing_user = True
        elif existing_username_user is not None:
            registration = RegistrationRequest.objects.create(
                **request_values,
                official_record=record,
                status=RegistrationStatus.NEEDS_REVIEW,
                internal_reason="USERNAME_ALREADY_IN_USE",
            )
            record_audit(actor=None, action="student.registration_submitted", entity_type="RegistrationRequest", object_id=registration.id, metadata={"status": registration.status})
            return registration
        else:
            user = User(username=record.student_id, role=UserRole.STUDENT, is_active=False)

        try:
            validate_password(data["password"], user=user)
        except DjangoValidationError as exc:
            raise RegistrationWorkflowError(" ".join(exc.messages)) from exc
        user.set_password(data["password"])
        if reuse_existing_user:
            user.is_active = False
            user.save(update_fields=["password", "is_active", "updated_at"])
        else:
            user.save()
            StudentProfile.objects.create(user=user, official_record=record)

        try:
            registration_request = RegistrationRequest.objects.create(
                **request_values,
                official_record=record,
                user=user,
                status=RegistrationStatus.PENDING_ACTIVATION,
            )
        except IntegrityError:
            # The unique pending-request constraint protects concurrent submissions.
            # This savepoint rolls back the account/profile created in this attempt.
            raise
        record_audit(actor=None, action="student.registration_submitted", entity_type="RegistrationRequest", object_id=registration_request.id, metadata={"status": registration_request.status})
        return registration_request


def decide_registration_request(
    request_id,
    *,
    decision: str,
    reviewer: User,
    note: str = "",
) -> RegistrationRequest:
    """Approve or reject a matched registration; unmatched exceptions cannot approve."""
    if decision not in {"approve", "reject"}:
        raise RegistrationWorkflowError("Decision must be 'approve' or 'reject'.")

    with transaction.atomic():
        # Lock only RegistrationRequest. The user foreign key is nullable, and
        # PostgreSQL rejects FOR UPDATE on the nullable side of that outer join.
        registration = (
            RegistrationRequest.objects.select_related("user")
            .select_for_update(of=("self",))
            .get(pk=request_id)
        )
        if registration.user_id:
            registration.user = User.objects.select_for_update().get(pk=registration.user_id)
        if registration.status not in {
            RegistrationStatus.PENDING_ACTIVATION,
            RegistrationStatus.NEEDS_REVIEW,
        }:
            raise RegistrationWorkflowError("This registration request has already been reviewed.")

        if decision == "approve":
            if registration.status != RegistrationStatus.PENDING_ACTIVATION or registration.user_id is None:
                raise RegistrationWorkflowError(
                    "This request has no verified account to activate. The official roster information must be corrected and the student must register again."
                )
            registration.user.is_active = True
            registration.user.save(update_fields=["is_active", "updated_at"])
            registration.status = RegistrationStatus.APPROVED
        else:
            if registration.user_id:
                registration.user.is_active = False
                registration.user.save(update_fields=["is_active", "updated_at"])
            registration.status = RegistrationStatus.REJECTED

        registration.reviewed_by = reviewer
        registration.reviewed_at = timezone.now()
        registration.review_note = note.strip()[:500]
        registration.save(
            update_fields=["status", "reviewed_by", "reviewed_at", "review_note"]
        )
        record_audit(
            actor=reviewer,
            action="student.registration_approved" if decision == "approve" else "student.registration_rejected",
            entity_type="RegistrationRequest",
            object_id=registration.id,
            metadata={"status": registration.status},
        )
        return registration
