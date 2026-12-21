"""Transactional inventory operations with proctor block-scope enforcement."""

from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.utils import timezone

from apps.accounts.models import UserRole
from apps.audit.services import record_audit
from apps.dormitories.models import BlockProctorAssignment
from apps.inventory.models import DamageRecord, DamageType, InventoryItem, IssuedItem, ItemReturn
from apps.placements.models import AssignmentStatus, BedAssignment


class InventoryOperationError(Exception):
    def __init__(self, message: str, *, code: str = "INVENTORY_INVALID", status_code: int = 400):
        super().__init__(message)
        self.code = code
        self.status_code = status_code


def _assert_proctor_block(actor, block_id):
    if not actor.is_authenticated or not actor.is_active or actor.role != UserRole.PROCTOR:
        raise InventoryOperationError(
            "Only an active block proctor may perform this inventory operation.",
            code="PROCTOR_REQUIRED",
            status_code=403,
        )
    if not BlockProctorAssignment.objects.filter(
        proctor=actor,
        block_id=block_id,
        is_active=True,
        block__is_active=True,
    ).exists():
        raise InventoryOperationError(
            "You are not assigned to the block containing this student's placement.",
            code="BLOCK_SCOPE_DENIED",
            status_code=403,
        )


def _quantity_returned(issued_item):
    return ItemReturn.objects.filter(issued_item=issued_item).aggregate(total=Sum("quantity"))["total"] or 0


def _quantity_missing(issued_item):
    return DamageRecord.objects.filter(
        issued_item=issued_item,
        damage_type=DamageType.MISSING,
    ).aggregate(total=Sum("quantity"))["total"] or 0


def _assert_clearance_not_approved(assignment):
    # Import locally to keep the inventory model layer independent of clearance.
    from apps.clearance.models import ClearanceRequest, ClearanceStatus

    if ClearanceRequest.objects.filter(assignment=assignment, status=ClearanceStatus.APPROVED).exists():
        raise InventoryOperationError(
            "Inventory cannot be changed after this placement has an approved clearance.",
            code="CLEARANCE_ALREADY_APPROVED",
            status_code=409,
        )


def issue_property(*, assignment_id, item_id, quantity, condition_at_issue, remarks, actor):
    try:
        with transaction.atomic():
            assignment = BedAssignment.objects.select_for_update(of=("self",)).select_related(
                "student__official_record", "bed__room__block", "academic_year"
            ).get(pk=assignment_id)
            if assignment.status != AssignmentStatus.ACTIVE:
                raise InventoryOperationError(
                    "Property can only be issued against an active placement.",
                    code="ASSIGNMENT_NOT_ACTIVE",
                    status_code=409,
                )
            _assert_proctor_block(actor, assignment.bed.room.block_id)
            _assert_clearance_not_approved(assignment)
            item = InventoryItem.objects.select_for_update().get(pk=item_id, is_active=True)
            if quantity < 1:
                raise InventoryOperationError("Quantity must be at least one.", code="INVALID_QUANTITY")
            if not condition_at_issue.strip():
                raise InventoryOperationError("Record the item's condition at issue.", code="ISSUE_CONDITION_REQUIRED")
            issued = IssuedItem.objects.create(
                assignment=assignment,
                item=item,
                quantity=quantity,
                must_return_at_issue=item.must_return,
                condition_at_issue=condition_at_issue.strip(),
                remarks=remarks.strip(),
                issued_by=actor,
            )
            from apps.notifications.models import NotificationCategory
            from apps.notifications.services import notify_user
            notify_user(
                user=assignment.student.user,
                category=NotificationCategory.INVENTORY,
                title="Dormitory property issued",
                message=f"{quantity} × {item.name} was recorded as issued to you.",
            )
            record_audit(
                actor=actor,
                action="inventory.item_issued",
                entity_type="IssuedItem",
                object_id=issued.id,
                metadata={
                    "student_id": assignment.student.official_record.student_id,
                    "item_code": item.code,
                    "quantity": quantity,
                    "block_id": str(assignment.bed.room.block_id),
                },
            )
            return issued
    except BedAssignment.DoesNotExist as exc:
        raise InventoryOperationError("The placement could not be found.", code="ASSIGNMENT_NOT_FOUND", status_code=404) from exc
    except InventoryItem.DoesNotExist as exc:
        raise InventoryOperationError("The selected property type is not active.", code="ITEM_TYPE_NOT_FOUND", status_code=404) from exc
    except IntegrityError as exc:
        raise InventoryOperationError("The inventory issue could not be saved. Refresh and try again.", code="ISSUE_CONFLICT", status_code=409) from exc


def return_property(*, issued_item_id, quantity, condition_on_return, remarks, actor):
    try:
        with transaction.atomic():
            reference = IssuedItem.objects.only("assignment_id").get(pk=issued_item_id)
            assignment = BedAssignment.objects.select_for_update(of=("self",)).select_related("bed__room__block").get(pk=reference.assignment_id)
            issued = IssuedItem.objects.select_for_update().select_related(
                "assignment__bed__room__block", "assignment__student__official_record", "item"
            ).get(pk=issued_item_id, assignment=assignment)
            _assert_proctor_block(actor, assignment.bed.room.block_id)
            _assert_clearance_not_approved(assignment)
            if quantity < 1:
                raise InventoryOperationError("Return quantity must be at least one.", code="INVALID_QUANTITY")
            if not condition_on_return.strip():
                raise InventoryOperationError("Record the condition of the returned item.", code="RETURN_CONDITION_REQUIRED")
            returned = _quantity_returned(issued)
            outstanding = issued.quantity - returned
            if quantity > outstanding:
                raise InventoryOperationError(
                    f"Only {outstanding} unit(s) remain outstanding for this issue.",
                    code="RETURN_EXCEEDS_OUTSTANDING",
                    status_code=409,
                )
            return_event = ItemReturn.objects.create(
                issued_item=issued,
                quantity=quantity,
                condition_on_return=condition_on_return.strip(),
                remarks=remarks.strip(),
                received_by=actor,
            )
            from apps.notifications.models import NotificationCategory
            from apps.notifications.services import notify_user
            notify_user(
                user=issued.assignment.student.user,
                category=NotificationCategory.INVENTORY,
                title="Dormitory property return recorded",
                message=f"A return of {quantity} × {issued.item.name} was recorded.",
            )
            record_audit(
                actor=actor,
                action="inventory.item_returned",
                entity_type="ItemReturn",
                object_id=return_event.id,
                metadata={
                    "issued_item_id": str(issued.id),
                    "student_id": issued.assignment.student.official_record.student_id,
                    "item_code": issued.item.code,
                    "quantity": quantity,
                    "outstanding_after_return": outstanding - quantity,
                },
            )
            return return_event
    except IssuedItem.DoesNotExist as exc:
        raise InventoryOperationError("The issued-item record does not exist.", code="ISSUED_ITEM_NOT_FOUND", status_code=404) from exc
    except IntegrityError as exc:
        raise InventoryOperationError("The return could not be saved. Refresh and try again.", code="RETURN_CONFLICT", status_code=409) from exc


def record_damage_or_missing(*, issued_item_id, damage_type, quantity, remarks, actor):
    try:
        with transaction.atomic():
            reference = IssuedItem.objects.only("assignment_id").get(pk=issued_item_id)
            assignment = BedAssignment.objects.select_for_update(of=("self",)).select_related("bed__room__block").get(pk=reference.assignment_id)
            issued = IssuedItem.objects.select_for_update().select_related(
                "assignment__bed__room__block", "assignment__student__official_record", "item"
            ).get(pk=issued_item_id, assignment=assignment)
            _assert_proctor_block(actor, assignment.bed.room.block_id)
            _assert_clearance_not_approved(assignment)
            if damage_type not in DamageType.values:
                raise InventoryOperationError("Choose DAMAGED or MISSING.", code="INVALID_DAMAGE_TYPE")
            if quantity < 1:
                raise InventoryOperationError("Quantity must be at least one.", code="INVALID_QUANTITY")
            if not remarks.strip():
                raise InventoryOperationError("An explanatory remark is required.", code="DAMAGE_REMARK_REQUIRED")

            if damage_type == DamageType.MISSING:
                outstanding = issued.quantity - _quantity_returned(issued)
                already_recorded_missing = _quantity_missing(issued)
                available_to_record = outstanding - already_recorded_missing
                if quantity > available_to_record:
                    raise InventoryOperationError(
                        f"Only {available_to_record} outstanding unit(s) can be newly recorded as missing.",
                        code="MISSING_QUANTITY_EXCEEDS_OUTSTANDING",
                        status_code=409,
                    )
            else:
                already_recorded_damaged = DamageRecord.objects.filter(
                    issued_item=issued,
                    damage_type=DamageType.DAMAGED,
                ).aggregate(total=Sum("quantity"))["total"] or 0
                returned = _quantity_returned(issued)
                available_to_record = returned - already_recorded_damaged
                if quantity > available_to_record:
                    raise InventoryOperationError(
                        f"Only {available_to_record} returned unit(s) can currently be recorded as damaged. Record the return first.",
                        code="DAMAGE_QUANTITY_EXCEEDS_RETURNED",
                        status_code=409,
                    )

            damage = DamageRecord.objects.create(
                issued_item=issued,
                damage_type=damage_type,
                quantity=quantity,
                remarks=remarks.strip(),
                recorded_by=actor,
            )
            from apps.notifications.models import NotificationCategory
            from apps.notifications.services import notify_user
            notify_user(
                user=issued.assignment.student.user,
                category=NotificationCategory.INVENTORY,
                title="Dormitory property inspection update",
                message=f"A {damage_type.lower()} finding was recorded for {quantity} × {issued.item.name}. Review your clearance details for remarks.",
            )
            record_audit(
                actor=actor,
                action=f"inventory.property_{damage_type.lower()}",
                entity_type="DamageRecord",
                object_id=damage.id,
                metadata={
                    "issued_item_id": str(issued.id),
                    "student_id": issued.assignment.student.official_record.student_id,
                    "item_code": issued.item.code,
                    "quantity": quantity,
                },
            )
            return damage
    except IssuedItem.DoesNotExist as exc:
        raise InventoryOperationError("The issued-item record does not exist.", code="ISSUED_ITEM_NOT_FOUND", status_code=404) from exc
    except IntegrityError as exc:
        raise InventoryOperationError("The property finding could not be saved. Refresh and try again.", code="DAMAGE_CONFLICT", status_code=409) from exc


def inventory_snapshot_for_assignment(assignment):
    """Return a serializable stock-of-property snapshot for inspection and clearance."""
    rows = []
    for issued in IssuedItem.objects.filter(assignment=assignment).select_related("item").order_by("issued_at"):
        returned = _quantity_returned(issued)
        missing = _quantity_missing(issued)
        outstanding = max(0, issued.quantity - returned)
        unaccounted = max(0, outstanding - missing) if issued.must_return_at_issue else 0
        damages = list(
            issued.damage_records.order_by("created_at").values(
                "id", "damage_type", "quantity", "remarks", "created_at"
            )
        )
        returns = list(
            issued.returns.order_by("returned_at").values(
                "quantity", "condition_on_return", "remarks", "returned_at"
            )
        )
        rows.append({
            "issued_item_id": str(issued.id),
            "item_code": issued.item.code,
            "item_name": issued.item.name,
            "must_return": issued.must_return_at_issue,
            "issued_quantity": issued.quantity,
            "returned_quantity": returned,
            "outstanding_quantity": outstanding,
            "missing_recorded_quantity": missing,
            "unaccounted_quantity": unaccounted,
            "condition_at_issue": issued.condition_at_issue,
            "returns": [
                {**record, "returned_at": record["returned_at"].isoformat()}
                for record in returns
            ],
            "damage_records": [
                {
                    **record,
                    "id": str(record["id"]),
                    "created_at": record["created_at"].isoformat(),
                }
                for record in damages
            ],
        })
    return rows
