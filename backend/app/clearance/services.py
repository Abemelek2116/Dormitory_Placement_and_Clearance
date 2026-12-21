"""Clearance state transitions and independently authorized receipt verification."""

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.models import UserRole
from apps.audit.services import record_audit
from apps.dormitories.models import BlockProctorAssignment
from apps.inventory.models import DamageRecord, DamageType, IssuedItem
from apps.inventory.services import inventory_snapshot_for_assignment
from apps.placements.models import AcademicYear, AssignmentStatus, BedAssignment
from apps.students.models import StudentProfile

from .models import (
    ClearanceEvent,
    ClearanceEventType,
    ClearanceInspection,
    ClearancePolicy,
    ClearanceRequest,
    ClearanceStatus,
    PaymentVerificationOutcome,
    PaymentVerificationRecord,
)


class ClearanceOperationError(Exception):
    def __init__(self, message: str, *, code: str = "CLEARANCE_INVALID", status_code: int = 400, blockers=None):
        super().__init__(message)
        self.code = code
        self.status_code = status_code
        self.blockers = blockers or []


def can_verify_payment(user):
    return bool(
        user.is_authenticated
        and user.is_active
        and (user.is_superuser or user.has_perm("clearance.verify_payment"))
    )


def _assert_proctor_scope(actor, block_id):
    if not actor.is_authenticated or not actor.is_active or actor.role != UserRole.PROCTOR:
        raise ClearanceOperationError(
            "Only an active block proctor may inspect or decide clearance.",
            code="PROCTOR_REQUIRED",
            status_code=403,
        )
    if not BlockProctorAssignment.objects.filter(
        proctor=actor,
        block_id=block_id,
        is_active=True,
        block__is_active=True,
    ).exists():
        raise ClearanceOperationError(
            "You are not assigned to the block containing this student's placement.",
            code="BLOCK_SCOPE_DENIED",
            status_code=403,
        )


def get_clearance_policy(academic_year, *, create=True):
    if create:
        policy, _created = ClearancePolicy.objects.get_or_create(academic_year=academic_year)
        return policy
    return ClearancePolicy.objects.filter(academic_year=academic_year).first()


def _event(*, clearance, actor, event_type, note="", metadata=None):
    return ClearanceEvent.objects.create(
        clearance=clearance,
        actor=actor,
        event_type=event_type,
        note=note,
        metadata=metadata or {},
    )


def submit_clearance_request(*, student_user, academic_year_id):
    try:
        with transaction.atomic():
            academic_year = AcademicYear.objects.select_for_update().get(pk=academic_year_id)
            # An academic year can be closed for new placements while students
            # still need to clear an existing active placement at year-end.
            student = StudentProfile.objects.select_for_update().select_related("user", "official_record").get(user=student_user)
            assignment = BedAssignment.objects.select_for_update().select_related(
                "bed__room__block", "academic_year"
            ).filter(
                student=student,
                academic_year=academic_year,
                status=AssignmentStatus.ACTIVE,
            ).first()
            if assignment is None:
                raise ClearanceOperationError(
                    "You do not have an active placement for the selected academic year.",
                    code="ACTIVE_PLACEMENT_REQUIRED",
                    status_code=409,
                )

            existing = ClearanceRequest.objects.select_for_update().filter(assignment=assignment).first()
            if existing and existing.status == ClearanceStatus.APPROVED:
                raise ClearanceOperationError(
                    "This placement already has an approved clearance.",
                    code="CLEARANCE_ALREADY_APPROVED",
                    status_code=409,
                )
            if existing and existing.status == ClearanceStatus.SUBMITTED:
                raise ClearanceOperationError(
                    "A clearance request is already awaiting review.",
                    code="CLEARANCE_ALREADY_SUBMITTED",
                    status_code=409,
                )

            if existing:
                existing.status = ClearanceStatus.SUBMITTED
                existing.hold_reason = ""
                existing.decision_note = ""
                existing.decided_by = None
                existing.decided_at = None
                existing.approved_at = None
                existing.submitted_by = student_user
                existing.submitted_at = timezone.now()
                existing.save(update_fields=[
                    "status", "hold_reason", "decision_note", "decided_by", "decided_at",
                    "approved_at", "submitted_by", "submitted_at",
                ])
                clearance = existing
                event_type = ClearanceEventType.RESUBMITTED
            else:
                clearance = ClearanceRequest.objects.create(
                    assignment=assignment,
                    submitted_by=student_user,
                    status=ClearanceStatus.SUBMITTED,
                )
                event_type = ClearanceEventType.SUBMITTED

            from apps.dormitories.models import BlockProctorAssignment
            from apps.notifications.models import NotificationCategory
            from apps.notifications.services import notify_users
            proctor_users = [item.proctor for item in BlockProctorAssignment.objects.filter(
                block_id=assignment.bed.room.block_id, is_active=True, proctor__is_active=True
            ).select_related("proctor")]
            notify_users(
                users=proctor_users,
                category=NotificationCategory.CLEARANCE,
                title="Student clearance request submitted",
                message=f"Student {student.official_record.student_id} submitted a clearance request for {academic_year.name}.",
            )
            _event(
                clearance=clearance,
                actor=student_user,
                event_type=event_type,
                note="Student submitted the dormitory clearance request.",
                metadata={"academic_year": academic_year.name},
            )
            record_audit(
                actor=student_user,
                action="clearance.request_submitted" if event_type == ClearanceEventType.SUBMITTED else "clearance.request_resubmitted",
                entity_type="ClearanceRequest",
                object_id=clearance.id,
                metadata={"student_id": student.official_record.student_id, "academic_year": academic_year.name},
            )
            return clearance
    except AcademicYear.DoesNotExist as exc:
        raise ClearanceOperationError("The selected academic year does not exist.", code="ACADEMIC_YEAR_NOT_FOUND", status_code=404) from exc
    except StudentProfile.DoesNotExist as exc:
        raise ClearanceOperationError("No verified student profile is linked to this account.", code="STUDENT_PROFILE_NOT_FOUND", status_code=404) from exc
    except IntegrityError as exc:
        raise ClearanceOperationError("A clearance request already exists or changed concurrently. Refresh and try again.", code="CLEARANCE_CONFLICT", status_code=409) from exc


def create_clearance_inspection(*, clearance_id, actor, inspection_complete, condition_summary):
    try:
        with transaction.atomic():
            # Keep one lock order across submission, inspection, verification and
            # decision: placement first, then clearance, then inventory rows.
            reference = ClearanceRequest.objects.only("assignment_id").get(pk=clearance_id)
            assignment = BedAssignment.objects.select_for_update(of=("self",)).select_related(
                "bed__room__block", "student__official_record", "academic_year"
            ).get(pk=reference.assignment_id)
            clearance = ClearanceRequest.objects.select_for_update(of=("self",)).select_related(
                "assignment__bed__room__block", "assignment__student__official_record", "assignment__academic_year"
            ).get(pk=clearance_id, assignment=assignment)
            _assert_proctor_scope(actor, assignment.bed.room.block_id)
            list(IssuedItem.objects.select_for_update().filter(assignment=assignment).order_by("pk").values_list("pk", flat=True))
            if clearance.status == ClearanceStatus.APPROVED:
                raise ClearanceOperationError("Approved clearance cannot be inspected again.", code="CLEARANCE_ALREADY_APPROVED", status_code=409)
            if clearance.status not in {ClearanceStatus.SUBMITTED, ClearanceStatus.ON_HOLD}:
                raise ClearanceOperationError("This clearance is not available for inspection.", code="CLEARANCE_NOT_REVIEWABLE", status_code=409)
            snapshot = inventory_snapshot_for_assignment(clearance.assignment)
            inspection = ClearanceInspection.objects.create(
                clearance=clearance,
                inspector=actor,
                inspection_complete=bool(inspection_complete),
                condition_summary=condition_summary.strip(),
                inventory_snapshot=snapshot,
            )
            _event(
                clearance=clearance,
                actor=actor,
                event_type=ClearanceEventType.INSPECTED,
                note=condition_summary.strip(),
                metadata={
                    "inspection_id": str(inspection.id),
                    "inspection_complete": inspection.inspection_complete,
                    "inventory_item_count": len(snapshot),
                },
            )
            record_audit(
                actor=actor,
                action="clearance.inspection_recorded",
                entity_type="ClearanceInspection",
                object_id=inspection.id,
                metadata={"clearance_id": str(clearance.id), "inspection_complete": inspection.inspection_complete},
            )
            return inspection
    except ClearanceRequest.DoesNotExist as exc:
        raise ClearanceOperationError("The clearance request does not exist.", code="CLEARANCE_NOT_FOUND", status_code=404) from exc


def create_payment_verification(*, clearance_id, actor, receipt_reference, outcome, damage_record_ids, remarks=""):
    if not can_verify_payment(actor):
        raise ClearanceOperationError(
            "Your account does not have the separate receipt-verification permission.",
            code="PAYMENT_VERIFICATION_PERMISSION_REQUIRED",
            status_code=403,
        )
    try:
        with transaction.atomic():
            reference = ClearanceRequest.objects.only("assignment_id").get(pk=clearance_id)
            assignment = BedAssignment.objects.select_for_update(of=("self",)).select_related(
                "student__official_record", "academic_year"
            ).get(pk=reference.assignment_id)
            clearance = ClearanceRequest.objects.select_for_update(of=("self",)).select_related(
                "assignment__student__official_record", "assignment__academic_year"
            ).get(pk=clearance_id, assignment=assignment)
            if clearance.status == ClearanceStatus.APPROVED:
                raise ClearanceOperationError("An approved clearance cannot receive another payment verification.", code="CLEARANCE_ALREADY_APPROVED", status_code=409)
            if outcome not in PaymentVerificationOutcome.values:
                raise ClearanceOperationError("Choose VERIFIED or REJECTED.", code="INVALID_VERIFICATION_OUTCOME")
            receipt_reference = receipt_reference.strip()
            if not receipt_reference:
                raise ClearanceOperationError("A receipt reference is required.", code="RECEIPT_REFERENCE_REQUIRED")
            damage_records = list(
                DamageRecord.objects.select_for_update().filter(
                    pk__in=damage_record_ids,
                    issued_item__assignment=clearance.assignment,
                )
            )
            if not damage_records:
                raise ClearanceOperationError(
                    "Select at least one damage or missing-property record covered by this receipt.",
                    code="DAMAGE_RECORDS_REQUIRED",
                )
            if len({str(item.id) for item in damage_records}) != len(set(str(value) for value in damage_record_ids)):
                raise ClearanceOperationError(
                    "One or more selected damage records do not belong to this clearance.",
                    code="INVALID_DAMAGE_RECORD_SCOPE",
                    status_code=400,
                )

            verification = PaymentVerificationRecord.objects.create(
                clearance=clearance,
                receipt_reference=receipt_reference,
                outcome=outcome,
                verifier=actor,
                remarks=remarks.strip(),
            )
            verification.damage_records.set(damage_records)
            event_type = (
                ClearanceEventType.PAYMENT_VERIFIED
                if outcome == PaymentVerificationOutcome.VERIFIED
                else ClearanceEventType.PAYMENT_REJECTED
            )
            _event(
                clearance=clearance,
                actor=actor,
                event_type=event_type,
                note=remarks.strip(),
                metadata={
                    "verification_id": str(verification.id),
                    "outcome": outcome,
                    "covered_damage_record_ids": [str(item.id) for item in damage_records],
                },
            )
            record_audit(
                actor=actor,
                action="clearance.payment_verification_recorded",
                entity_type="PaymentVerificationRecord",
                object_id=verification.id,
                metadata={
                    "clearance_id": str(clearance.id),
                    "outcome": outcome,
                    "covered_damage_record_count": len(damage_records),
                },
            )
            return verification
    except ClearanceRequest.DoesNotExist as exc:
        raise ClearanceOperationError("The clearance request does not exist.", code="CLEARANCE_NOT_FOUND", status_code=404) from exc
    except IntegrityError as exc:
        raise ClearanceOperationError("The receipt verification could not be saved. Refresh and try again.", code="PAYMENT_VERIFICATION_CONFLICT", status_code=409) from exc


def clearance_blockers(clearance, *, policy=None):
    """Re-evaluate current inventory, policy, inspection and receipt conditions.

    When called from an approval transaction, pass the policy row already locked
    by that transaction so a concurrent administrator update cannot change the
    decision between blocker evaluation and approval.
    """
    blockers = []
    snapshot = inventory_snapshot_for_assignment(clearance.assignment)
    latest_inspection = clearance.inspections.order_by("-inspected_at").first()
    if (
        latest_inspection is None
        or not latest_inspection.inspection_complete
        or latest_inspection.inspected_at < clearance.submitted_at
    ):
        blockers.append({
            "code": "INSPECTION_INCOMPLETE",
            "detail": "A completed proctor property inspection after the latest clearance submission is required before approval.",
        })
    elif latest_inspection.inventory_snapshot != snapshot:
        blockers.append({
            "code": "INSPECTION_OUT_OF_DATE",
            "detail": "Inventory changed after the latest inspection. The assigned proctor must record a fresh inspection before approval.",
        })

    if policy is None:
        policy = get_clearance_policy(clearance.assignment.academic_year)
    unaccounted = [
        item for item in snapshot
        if item["must_return"] and item["unaccounted_quantity"] > 0
    ]
    if policy.require_returnable_property_returned and unaccounted:
        blockers.append({
            "code": "PROPERTY_NOT_ACCOUNTED_FOR",
            "detail": "Some returnable property has not been returned or recorded as missing.",
            "items": [
                {"item_name": item["item_name"], "quantity": item["unaccounted_quantity"]}
                for item in unaccounted
            ],
        })

    damage_records = list(
        DamageRecord.objects.filter(issued_item__assignment=clearance.assignment).select_related("issued_item__item").order_by("created_at")
    )
    if damage_records:
        payment_required = policy.payment_verification_required_for_damage_or_missing
        if payment_required is None:
            blockers.append({
                "code": "PAYMENT_POLICY_UNCONFIRMED",
                "detail": "The university has not confirmed whether damage or missing-property cases require receipt verification. An administrator must configure the academic-year policy before approval.",
            })
        elif payment_required:
            covered_ids = set()
            verified_records = PaymentVerificationRecord.objects.filter(
                clearance=clearance,
                outcome=PaymentVerificationOutcome.VERIFIED,
            ).prefetch_related("damage_records")
            for verification in verified_records:
                covered_ids.update(str(item_id) for item_id in verification.damage_records.values_list("id", flat=True))
            uncovered = [item for item in damage_records if str(item.id) not in covered_ids]
            if uncovered:
                blockers.append({
                    "code": "PAYMENT_VERIFICATION_REQUIRED",
                    "detail": "Every recorded damage or missing-property finding must be covered by an authorized verified receipt.",
                    "damage_records": [
                        {
                            "id": str(item.id),
                            "item_name": item.issued_item.item.name,
                            "damage_type": item.damage_type,
                            "quantity": item.quantity,
                        }
                        for item in uncovered
                    ],
                })

    return blockers, snapshot


def decide_clearance(*, clearance_id, actor, decision, note=""):
    if decision not in {"APPROVE", "HOLD"}:
        raise ClearanceOperationError("Choose APPROVE or HOLD.", code="INVALID_CLEARANCE_DECISION")
    if decision == "HOLD" and not note.strip():
        raise ClearanceOperationError("A clear reason is required when placing clearance on hold.", code="HOLD_REASON_REQUIRED")

    try:
        with transaction.atomic():
            reference = ClearanceRequest.objects.only("assignment_id").get(pk=clearance_id)
            assignment = BedAssignment.objects.select_for_update(of=("self",)).select_related(
                "bed__room__block", "student__official_record", "academic_year"
            ).get(pk=reference.assignment_id)
            clearance = ClearanceRequest.objects.select_for_update(of=("self",)).select_related(
                "assignment__bed__room__block", "assignment__academic_year", "assignment__student__official_record"
            ).get(pk=clearance_id, assignment=assignment)
            _assert_proctor_scope(actor, assignment.bed.room.block_id)
            list(IssuedItem.objects.select_for_update().filter(assignment=assignment).order_by("pk").values_list("pk", flat=True))
            if clearance.status == ClearanceStatus.APPROVED:
                raise ClearanceOperationError("This clearance has already been approved.", code="CLEARANCE_ALREADY_APPROVED", status_code=409)
            if clearance.status != ClearanceStatus.SUBMITTED:
                raise ClearanceOperationError("Only a submitted clearance can receive a final decision. Resubmit a held request first.", code="CLEARANCE_NOT_SUBMITTED", status_code=409)

            now = timezone.now()
            if decision == "HOLD":
                clearance.status = ClearanceStatus.ON_HOLD
                clearance.hold_reason = note.strip()
                clearance.decision_note = note.strip()
                clearance.decided_by = actor
                clearance.decided_at = now
                clearance.approved_at = None
                clearance.save(update_fields=[
                    "status", "hold_reason", "decision_note", "decided_by", "decided_at", "approved_at",
                ])
                from apps.notifications.models import NotificationCategory
                from apps.notifications.services import notify_user
                notify_user(
                    user=clearance.assignment.student.user,
                    category=NotificationCategory.CLEARANCE,
                    title="Clearance request placed on hold",
                    message=note.strip(),
                )
                _event(
                    clearance=clearance,
                    actor=actor,
                    event_type=ClearanceEventType.PLACED_ON_HOLD,
                    note=note.strip(),
                    metadata={"student_id": clearance.assignment.student.official_record.student_id},
                )
                record_audit(
                    actor=actor,
                    action="clearance.placed_on_hold",
                    entity_type="ClearanceRequest",
                    object_id=clearance.id,
                    metadata={"student_id": clearance.assignment.student.official_record.student_id},
                )
                return clearance

            # Lock the policy before evaluating blockers. The policy API takes the
            # same row lock, so approval uses one stable policy snapshot throughout.
            policy, _created = ClearancePolicy.objects.select_for_update().get_or_create(
                academic_year=clearance.assignment.academic_year
            )
            blockers, snapshot = clearance_blockers(clearance, policy=policy)
            if blockers:
                raise ClearanceOperationError(
                    "Clearance cannot be approved until all applicable conditions are satisfied.",
                    code="CLEARANCE_REQUIREMENTS_UNSATISFIED",
                    status_code=409,
                    blockers=blockers,
                )

            clearance.status = ClearanceStatus.APPROVED
            clearance.hold_reason = ""
            clearance.decision_note = note.strip()
            clearance.decided_by = actor
            clearance.decided_at = now
            clearance.approved_at = now
            clearance.save(update_fields=[
                "status", "hold_reason", "decision_note", "decided_by", "decided_at", "approved_at",
            ])

            released = False
            if policy.release_bed_on_approval is True and clearance.assignment.status == AssignmentStatus.ACTIVE:
                assignment = BedAssignment.objects.select_for_update().get(pk=clearance.assignment_id)
                assignment.status = AssignmentStatus.RELEASED
                assignment.released_at = now
                assignment.remarks = (assignment.remarks + " Clearance approved.").strip()
                assignment.save(update_fields=["status", "released_at", "remarks"])
                released = True

            from apps.notifications.models import NotificationCategory
            from apps.notifications.services import notify_user
            notify_user(
                user=clearance.assignment.student.user,
                category=NotificationCategory.CLEARANCE,
                title="Dormitory clearance approved",
                message=f"Your dormitory clearance for {clearance.assignment.academic_year.name} has been approved. Your clearance slip is ready.",
            )
            _event(
                clearance=clearance,
                actor=actor,
                event_type=ClearanceEventType.APPROVED,
                note=note.strip(),
                metadata={
                    "student_id": clearance.assignment.student.official_record.student_id,
                    "bed_released": released,
                    "inventory_item_count": len(snapshot),
                    "policy_snapshot": {
                        "require_returnable_property_returned": policy.require_returnable_property_returned,
                        "payment_verification_required_for_damage_or_missing": policy.payment_verification_required_for_damage_or_missing,
                        "release_bed_on_approval": policy.release_bed_on_approval,
                        "policy_notes": policy.policy_notes,
                    },
                },
            )
            record_audit(
                actor=actor,
                action="clearance.approved",
                entity_type="ClearanceRequest",
                object_id=clearance.id,
                metadata={
                    "student_id": clearance.assignment.student.official_record.student_id,
                    "bed_released": released,
                    "policy_snapshot": {
                        "require_returnable_property_returned": policy.require_returnable_property_returned,
                        "payment_verification_required_for_damage_or_missing": policy.payment_verification_required_for_damage_or_missing,
                        "release_bed_on_approval": policy.release_bed_on_approval,
                        "policy_notes": policy.policy_notes,
                    },
                },
            )
            return clearance
    except ClearanceRequest.DoesNotExist as exc:
        raise ClearanceOperationError("The clearance request does not exist.", code="CLEARANCE_NOT_FOUND", status_code=404) from exc
    except IntegrityError as exc:
        raise ClearanceOperationError("The clearance decision could not be saved. Refresh and try again.", code="CLEARANCE_CONFLICT", status_code=409) from exc
