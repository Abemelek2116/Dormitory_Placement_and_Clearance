"""Role-scoped API views for property catalog, issue, return and damage records."""

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import UserRole
from apps.accounts.permissions import IsSystemAdministrator
from apps.audit.services import record_audit
from apps.dormitories.services.access import visible_blocks_for
from apps.inventory.models import DamageRecord, InventoryItem, IssuedItem, ItemReturn
from apps.inventory.services import (
    InventoryOperationError,
    issue_property,
    record_damage_or_missing,
    return_property,
)

from .serializers import (
    DamageCreateSerializer,
    DamageRecordSerializer,
    InventoryItemSerializer,
    IssueCreateSerializer,
    IssuedItemSerializer,
    ItemReturnSerializer,
    ReturnCreateSerializer,
)


def _operation_error(exc):
    return Response({"code": exc.code, "detail": str(exc)}, status=exc.status_code)


def _paginate(request, queryset, serializer_class, view):
    paginator = PageNumberPagination()
    paginator.page_size = 25
    paginator.page_size_query_param = "page_size"
    paginator.max_page_size = 100
    page = paginator.paginate_queryset(queryset, request, view=view)
    return paginator.get_paginated_response(serializer_class(page, many=True).data)


def _staff_inventory_queryset(user, queryset):
    if user.is_superuser or user.role in {UserRole.SYSTEM_ADMIN, UserRole.COORDINATOR}:
        return queryset
    if user.role == UserRole.PROCTOR:
        return queryset.filter(issued_item__assignment__bed__room__block__in=visible_blocks_for(user)) if queryset.model is not IssuedItem else queryset.filter(assignment__bed__room__block__in=visible_blocks_for(user))
    if user.role == UserRole.STUDENT:
        return queryset.filter(issued_item__assignment__student__user=user) if queryset.model is not IssuedItem else queryset.filter(assignment__student__user=user)
    return queryset.none()


class InventoryItemTypeListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role not in {UserRole.SYSTEM_ADMIN, UserRole.COORDINATOR, UserRole.PROCTOR} and not request.user.is_superuser:
            return Response({"detail": "Access denied."}, status=status.HTTP_403_FORBIDDEN)
        queryset = InventoryItem.objects.all()
        if request.user.role != UserRole.SYSTEM_ADMIN and not request.user.is_superuser:
            queryset = queryset.filter(is_active=True)
        return _paginate(request, queryset, InventoryItemSerializer, self)

    def post(self, request):
        if not (request.user.is_superuser or request.user.role == UserRole.SYSTEM_ADMIN):
            return Response({"detail": "Only a system administrator may manage property types."}, status=status.HTTP_403_FORBIDDEN)
        serializer = InventoryItemSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                item = serializer.save(created_by=request.user)
                record_audit(
                    actor=request.user,
                    action="inventory.item_type_created",
                    entity_type="InventoryItem",
                    object_id=item.id,
                    metadata={"code": item.code, "name": item.name, "must_return": item.must_return},
                )
        except IntegrityError:
            return Response({"code": "ITEM_TYPE_EXISTS", "detail": "An item with this code or name already exists."}, status=status.HTTP_409_CONFLICT)
        return Response(InventoryItemSerializer(item).data, status=status.HTTP_201_CREATED)


class InventoryItemTypeDetailView(APIView):
    permission_classes = [IsSystemAdministrator]

    def patch(self, request, item_id):
        try:
            with transaction.atomic():
                item = get_object_or_404(InventoryItem.objects.select_for_update(), pk=item_id)
                before = {
                    "code": item.code,
                    "name": item.name,
                    "description": item.description,
                    "must_return": item.must_return,
                    "is_active": item.is_active,
                }
                serializer = InventoryItemSerializer(item, data=request.data, partial=True)
                serializer.is_valid(raise_exception=True)
                if item.issues.exists():
                    protected = {"code", "name", "must_return"}
                    changed = [
                        field for field in protected
                        if field in serializer.validated_data and serializer.validated_data[field] != getattr(item, field)
                    ]
                    if changed:
                        return Response(
                            {
                                "code": "ITEM_TYPE_HAS_HISTORY",
                                "detail": "Item code, name and return policy cannot be changed after issues exist. Deactivate this type and create a new one instead.",
                            },
                            status=status.HTTP_409_CONFLICT,
                        )
                item = serializer.save()
                after = {
                    "code": item.code,
                    "name": item.name,
                    "description": item.description,
                    "must_return": item.must_return,
                    "is_active": item.is_active,
                }
                record_audit(
                    actor=request.user,
                    action="inventory.item_type_updated",
                    entity_type="InventoryItem",
                    object_id=item.id,
                    metadata={"before": before, "after": after},
                )
        except IntegrityError:
            return Response({"code": "ITEM_TYPE_EXISTS", "detail": "An item with this code or name already exists."}, status=status.HTTP_409_CONFLICT)
        except ValidationError as exc:
            return Response({"code": "ITEM_TYPE_HAS_HISTORY", "detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response(InventoryItemSerializer(item).data)


class InventoryIssueListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        queryset = IssuedItem.objects.select_related(
            "assignment__student__official_record", "assignment__academic_year",
            "assignment__bed__room__block", "item", "issued_by",
        ).prefetch_related("returns", "damage_records")
        queryset = _staff_inventory_queryset(request.user, queryset)
        if request.user.role not in {UserRole.SYSTEM_ADMIN, UserRole.COORDINATOR, UserRole.PROCTOR, UserRole.STUDENT} and not request.user.is_superuser:
            return Response({"detail": "Access denied."}, status=status.HTTP_403_FORBIDDEN)
        assignment_id = request.query_params.get("assignment")
        if assignment_id:
            queryset = queryset.filter(assignment_id=assignment_id)
        search = request.query_params.get("search", "").strip()
        if search:
            queryset = queryset.filter(
                Q(assignment__student__official_record__student_id__icontains=search)
                | Q(assignment__student__official_record__full_name__icontains=search)
                | Q(item__name__icontains=search)
            )
        return _paginate(request, queryset, IssuedItemSerializer, self)

    def post(self, request):
        if request.user.role != UserRole.PROCTOR:
            return Response({"detail": "Only a block proctor may issue property."}, status=status.HTTP_403_FORBIDDEN)
        serializer = IssueCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            issued = issue_property(
                assignment_id=serializer.validated_data["assignment"],
                item_id=serializer.validated_data["item"].id,
                quantity=serializer.validated_data["quantity"],
                condition_at_issue=serializer.validated_data["condition_at_issue"],
                remarks=serializer.validated_data.get("remarks", ""),
                actor=request.user,
            )
        except InventoryOperationError as exc:
            return _operation_error(exc)
        issued = IssuedItem.objects.select_related(
            "assignment__student__official_record", "assignment__academic_year",
            "assignment__bed__room__block", "item", "issued_by",
        ).prefetch_related("returns", "damage_records").get(pk=issued.pk)
        return Response(IssuedItemSerializer(issued).data, status=status.HTTP_201_CREATED)


class ItemReturnListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        queryset = ItemReturn.objects.select_related(
            "issued_item__assignment__student__official_record",
            "issued_item__assignment__bed__room__block",
            "issued_item__item", "received_by",
        )
        queryset = _staff_inventory_queryset(request.user, queryset)
        if request.user.role not in {UserRole.SYSTEM_ADMIN, UserRole.COORDINATOR, UserRole.PROCTOR, UserRole.STUDENT} and not request.user.is_superuser:
            return Response({"detail": "Access denied."}, status=status.HTTP_403_FORBIDDEN)
        return _paginate(request, queryset, ItemReturnSerializer, self)

    def post(self, request):
        if request.user.role != UserRole.PROCTOR:
            return Response({"detail": "Only a block proctor may record property returns."}, status=status.HTTP_403_FORBIDDEN)
        serializer = ReturnCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            returned = return_property(
                issued_item_id=serializer.validated_data["issued_item"],
                quantity=serializer.validated_data["quantity"],
                condition_on_return=serializer.validated_data["condition_on_return"],
                remarks=serializer.validated_data.get("remarks", ""),
                actor=request.user,
            )
        except InventoryOperationError as exc:
            return _operation_error(exc)
        returned = ItemReturn.objects.select_related(
            "issued_item__assignment__student__official_record", "issued_item__item", "received_by"
        ).get(pk=returned.pk)
        return Response(ItemReturnSerializer(returned).data, status=status.HTTP_201_CREATED)


class DamageRecordListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        queryset = DamageRecord.objects.select_related(
            "issued_item__assignment__student__official_record",
            "issued_item__assignment__bed__room__block",
            "issued_item__item", "recorded_by",
        )
        queryset = _staff_inventory_queryset(request.user, queryset)
        if request.user.role not in {UserRole.SYSTEM_ADMIN, UserRole.COORDINATOR, UserRole.PROCTOR, UserRole.STUDENT} and not request.user.is_superuser:
            return Response({"detail": "Access denied."}, status=status.HTTP_403_FORBIDDEN)
        return _paginate(request, queryset, DamageRecordSerializer, self)

    def post(self, request):
        if request.user.role != UserRole.PROCTOR:
            return Response({"detail": "Only a block proctor may record damage or missing property."}, status=status.HTTP_403_FORBIDDEN)
        serializer = DamageCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            damage = record_damage_or_missing(
                issued_item_id=serializer.validated_data["issued_item"],
                damage_type=serializer.validated_data["damage_type"],
                quantity=serializer.validated_data["quantity"],
                remarks=serializer.validated_data["remarks"],
                actor=request.user,
            )
        except InventoryOperationError as exc:
            return _operation_error(exc)
        damage = DamageRecord.objects.select_related(
            "issued_item__assignment__student__official_record", "issued_item__assignment__bed__room__block",
            "issued_item__item", "recorded_by",
        ).get(pk=damage.pk)
        return Response(DamageRecordSerializer(damage).data, status=status.HTTP_201_CREATED)
