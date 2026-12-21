"""Server-enforced CRUD and read APIs for dormitory structure."""

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import UserRole
from apps.audit.services import record_audit
from apps.dormitories.models import (
    Bed,
    BlockProctorAssignment,
    DormitoryBlock,
    GenderCategory,
    RosterGenderMapping,
    Room,
)
from apps.dormitories.services.access import (
    annotate_bed_occupancy,
    annotate_block_occupancy,
    annotate_room_occupancy,
    visible_blocks_for,
)
from apps.dormitories.services.assignments import (
    BlockAssignmentError,
    assign_proctor,
    end_proctor_assignment,
)
from .serializers import (
    BedSerializer,
    BlockProctorAssignmentCreateSerializer,
    BlockProctorAssignmentSerializer,
    DormitoryBlockSerializer,
    GenderCategorySerializer,
    RosterGenderMappingSerializer,
    RoomSerializer,
)


def _is_admin(user):
    return bool(
        user.is_authenticated
        and user.is_active
        and (user.is_superuser or user.role == UserRole.SYSTEM_ADMIN)
    )


def _can_view_staff_dormitories(user):
    return bool(
        user.is_authenticated
        and user.is_active
        and (user.is_superuser or user.role in {UserRole.SYSTEM_ADMIN, UserRole.COORDINATOR, UserRole.PROCTOR})
    )


def _paginate(request, queryset, serializer_class, view):
    paginator = PageNumberPagination()
    paginator.page_size = 25
    paginator.page_size_query_param = "page_size"
    paginator.max_page_size = 100
    page = paginator.paginate_queryset(queryset, request, view=view)
    return paginator.get_paginated_response(serializer_class(page, many=True).data)


class DormitoryBlockListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not _can_view_staff_dormitories(request.user):
            return Response({"detail": "Students do not have access to dormitory administration records."}, status=status.HTTP_403_FORBIDDEN)
        queryset = annotate_block_occupancy(visible_blocks_for(request.user)).prefetch_related("compatible_gender_categories")
        active = request.query_params.get("active")
        if active in {"true", "false"}:
            queryset = queryset.filter(is_active=(active == "true"))
        search = request.query_params.get("search", "").strip()
        if search:
            queryset = queryset.filter(Q(code__icontains=search) | Q(name__icontains=search))
        return _paginate(request, queryset, DormitoryBlockSerializer, self)

    def post(self, request):
        if not _is_admin(request.user):
            return Response({"detail": "Only a system administrator may create dormitory blocks."}, status=status.HTTP_403_FORBIDDEN)
        serializer = DormitoryBlockSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                block = serializer.save()
                record_audit(
                    actor=request.user,
                    action="dormitory.block_created",
                    entity_type="DormitoryBlock",
                    object_id=block.id,
                    metadata={"code": block.code, "name": block.name},
                )
        except IntegrityError:
            return Response({"detail": "A block with this code or name already exists."}, status=status.HTTP_409_CONFLICT)
        return Response(DormitoryBlockSerializer(block).data, status=status.HTTP_201_CREATED)


class DormitoryBlockDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get_object(self, request, block_id):
        return get_object_or_404(
            visible_blocks_for(request.user).prefetch_related("compatible_gender_categories"),
            pk=block_id,
        )

    def get(self, request, block_id):
        if not _can_view_staff_dormitories(request.user):
            return Response({"detail": "Access denied."}, status=status.HTTP_403_FORBIDDEN)
        block = self.get_object(request, block_id)
        block = annotate_block_occupancy(DormitoryBlock.objects.filter(pk=block.pk)).prefetch_related("compatible_gender_categories").get()
        return Response(DormitoryBlockSerializer(block).data)

    def patch(self, request, block_id):
        if not _is_admin(request.user):
            return Response({"detail": "Only a system administrator may change dormitory blocks."}, status=status.HTTP_403_FORBIDDEN)
        try:
            with transaction.atomic():
                block = get_object_or_404(DormitoryBlock.objects.select_for_update(), pk=block_id)
                serializer = DormitoryBlockSerializer(block, data=request.data, partial=True)
                serializer.is_valid(raise_exception=True)
                old = {
                    "code": block.code,
                    "name": block.name,
                    "description": block.description,
                    "is_active": block.is_active,
                    "compatible_gender_category_ids": [str(value) for value in block.compatible_gender_categories.values_list("id", flat=True)],
                }
                block = serializer.save()
                record_audit(
                    actor=request.user,
                    action="dormitory.block_updated",
                    entity_type="DormitoryBlock",
                    object_id=block.id,
                    metadata={
                        "before": old,
                        "after": {
                            "code": block.code,
                            "name": block.name,
                            "description": block.description,
                            "is_active": block.is_active,
                            "compatible_gender_category_ids": [str(value) for value in block.compatible_gender_categories.values_list("id", flat=True)],
                        },
                    },
                )
        except IntegrityError:
            return Response({"detail": "A block with this code or name already exists."}, status=status.HTTP_409_CONFLICT)
        return Response(DormitoryBlockSerializer(annotate_block_occupancy(DormitoryBlock.objects.filter(pk=block.pk)).prefetch_related("compatible_gender_categories").get()).data)


class RoomListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not _can_view_staff_dormitories(request.user):
            return Response({"detail": "Students do not have access to room administration records."}, status=status.HTTP_403_FORBIDDEN)
        queryset = annotate_room_occupancy(Room.objects.filter(block__in=visible_blocks_for(request.user))).select_related("block").prefetch_related("compatible_gender_categories")
        block_id = request.query_params.get("block")
        if block_id:
            queryset = queryset.filter(block_id=block_id)
        active = request.query_params.get("active")
        if active in {"true", "false"}:
            queryset = queryset.filter(is_active=(active == "true"))
        search = request.query_params.get("search", "").strip()
        if search:
            queryset = queryset.filter(Q(room_number__icontains=search) | Q(block__code__icontains=search))
        return _paginate(request, queryset, RoomSerializer, self)

    def post(self, request):
        if not _is_admin(request.user):
            return Response({"detail": "Only a system administrator may create rooms."}, status=status.HTTP_403_FORBIDDEN)
        serializer = RoomSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                from apps.dormitories.models import DormitoryBlock

                block = get_object_or_404(
                    DormitoryBlock.objects.select_for_update(),
                    pk=serializer.validated_data["block"].pk,
                )
                if not block.is_active:
                    return Response({"detail": "Rooms can only be created under an active block."}, status=status.HTTP_409_CONFLICT)
                room = serializer.save(block=block)
                record_audit(actor=request.user, action="dormitory.room_created", entity_type="Room", object_id=room.id, metadata={"block_id": str(room.block_id), "room_number": room.room_number})
        except IntegrityError:
            return Response({"detail": "This room number already exists in the selected block."}, status=status.HTTP_409_CONFLICT)
        return Response(RoomSerializer(room).data, status=status.HTTP_201_CREATED)


class RoomDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, room_id):
        if not _can_view_staff_dormitories(request.user):
            return Response({"detail": "Access denied."}, status=status.HTTP_403_FORBIDDEN)
        room = get_object_or_404(Room.objects.filter(block__in=visible_blocks_for(request.user)), pk=room_id)
        room = annotate_room_occupancy(Room.objects.filter(pk=room.pk)).select_related("block").prefetch_related("compatible_gender_categories").get()
        return Response(RoomSerializer(room).data)

    def patch(self, request, room_id):
        if not _is_admin(request.user):
            return Response({"detail": "Only a system administrator may change rooms."}, status=status.HTTP_403_FORBIDDEN)
        try:
            with transaction.atomic():
                room = get_object_or_404(Room.objects.select_for_update().select_related("block"), pk=room_id)
                serializer = RoomSerializer(room, data=request.data, partial=True)
                serializer.is_valid(raise_exception=True)
                old = {
                    "room_number": room.room_number,
                    "block_id": str(room.block_id),
                    "department_label": room.department_label,
                    "batch_label": room.batch_label,
                    "is_active": room.is_active,
                    "compatible_gender_category_ids": [str(value) for value in room.compatible_gender_categories.values_list("id", flat=True)],
                }
                room = serializer.save()
                record_audit(
                    actor=request.user,
                    action="dormitory.room_updated",
                    entity_type="Room",
                    object_id=room.id,
                    metadata={
                        "before": old,
                        "after": {
                            "room_number": room.room_number,
                            "block_id": str(room.block_id),
                            "department_label": room.department_label,
                            "batch_label": room.batch_label,
                            "is_active": room.is_active,
                            "compatible_gender_category_ids": [str(value) for value in room.compatible_gender_categories.values_list("id", flat=True)],
                        },
                    },
                )
        except IntegrityError:
            return Response({"detail": "This room number already exists in the selected block."}, status=status.HTTP_409_CONFLICT)
        room = annotate_room_occupancy(Room.objects.filter(pk=room.pk)).select_related("block").prefetch_related("compatible_gender_categories").get()
        return Response(RoomSerializer(room).data)


class BedListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not _can_view_staff_dormitories(request.user):
            return Response({"detail": "Students do not have access to bed administration records."}, status=status.HTTP_403_FORBIDDEN)
        queryset = annotate_bed_occupancy(Bed.objects.filter(room__block__in=visible_blocks_for(request.user))).select_related("room", "room__block")
        room_id = request.query_params.get("room")
        block_id = request.query_params.get("block")
        if room_id:
            queryset = queryset.filter(room_id=room_id)
        if block_id:
            queryset = queryset.filter(room__block_id=block_id)
        active = request.query_params.get("active")
        if active in {"true", "false"}:
            queryset = queryset.filter(is_active=(active == "true"))
        return _paginate(request, queryset, BedSerializer, self)

    def post(self, request):
        if not _is_admin(request.user):
            return Response({"detail": "Only a system administrator may create beds."}, status=status.HTTP_403_FORBIDDEN)
        serializer = BedSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                room = get_object_or_404(
                    Room.objects.select_for_update().select_related("block"),
                    pk=serializer.validated_data["room"].pk,
                )
                if not room.is_active or not room.block.is_active:
                    return Response({"detail": "Beds can only be created under an active room in an active block."}, status=status.HTTP_409_CONFLICT)
                bed = serializer.save(room=room)
                record_audit(actor=request.user, action="dormitory.bed_created", entity_type="Bed", object_id=bed.id, metadata={"room_id": str(bed.room_id), "bed_label": bed.bed_label})
        except IntegrityError:
            return Response({"detail": "This bed label already exists in the selected room."}, status=status.HTTP_409_CONFLICT)
        return Response(BedSerializer(bed).data, status=status.HTTP_201_CREATED)


class BedDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, bed_id):
        if not _can_view_staff_dormitories(request.user):
            return Response({"detail": "Access denied."}, status=status.HTTP_403_FORBIDDEN)
        bed = get_object_or_404(Bed.objects.filter(room__block__in=visible_blocks_for(request.user)), pk=bed_id)
        bed = annotate_bed_occupancy(Bed.objects.filter(pk=bed.pk)).select_related("room", "room__block").get()
        return Response(BedSerializer(bed).data)

    def patch(self, request, bed_id):
        if not _is_admin(request.user):
            return Response({"detail": "Only a system administrator may change beds."}, status=status.HTTP_403_FORBIDDEN)
        try:
            with transaction.atomic():
                bed = get_object_or_404(Bed.objects.select_for_update().select_related("room", "room__block"), pk=bed_id)
                serializer = BedSerializer(bed, data=request.data, partial=True)
                serializer.is_valid(raise_exception=True)
                old = {
                    "bed_label": bed.bed_label,
                    "room_id": str(bed.room_id),
                    "description": bed.description,
                    "is_active": bed.is_active,
                }
                bed = serializer.save()
                record_audit(
                    actor=request.user,
                    action="dormitory.bed_updated",
                    entity_type="Bed",
                    object_id=bed.id,
                    metadata={
                        "before": old,
                        "after": {
                            "bed_label": bed.bed_label,
                            "room_id": str(bed.room_id),
                            "description": bed.description,
                            "is_active": bed.is_active,
                        },
                    },
                )
        except IntegrityError:
            return Response({"detail": "This bed label already exists in the selected room."}, status=status.HTTP_409_CONFLICT)
        bed = annotate_bed_occupancy(Bed.objects.filter(pk=bed.pk)).select_related("room", "room__block").get()
        return Response(BedSerializer(bed).data)


class GenderCategoryListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not (request.user.is_superuser or request.user.role in {UserRole.SYSTEM_ADMIN, UserRole.COORDINATOR}):
            return Response({"detail": "Only administrators and coordinators may view compatibility configuration."}, status=status.HTTP_403_FORBIDDEN)
        return Response(GenderCategorySerializer(GenderCategory.objects.all(), many=True).data)

    def post(self, request):
        if not _is_admin(request.user):
            return Response({"detail": "Only a system administrator may manage gender categories."}, status=status.HTTP_403_FORBIDDEN)
        serializer = GenderCategorySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                category = serializer.save()
                record_audit(actor=request.user, action="dormitory.gender_category_created", entity_type="GenderCategory", object_id=category.id, metadata={"code": category.code, "name": category.name})
        except IntegrityError:
            return Response({"detail": "A category with this code or name already exists."}, status=status.HTTP_409_CONFLICT)
        return Response(GenderCategorySerializer(category).data, status=status.HTTP_201_CREATED)


class GenderCategoryDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, category_id):
        if not _is_admin(request.user):
            return Response({"detail": "Only a system administrator may change gender categories."}, status=status.HTTP_403_FORBIDDEN)
        try:
            with transaction.atomic():
                category = get_object_or_404(GenderCategory.objects.select_for_update(), pk=category_id)
                serializer = GenderCategorySerializer(category, data=request.data, partial=True)
                serializer.is_valid(raise_exception=True)
                category = serializer.save()
                record_audit(actor=request.user, action="dormitory.gender_category_updated", entity_type="GenderCategory", object_id=category.id, metadata={"code": category.code, "name": category.name, "is_active": category.is_active})
        except IntegrityError:
            return Response({"detail": "A category with this code or name already exists."}, status=status.HTTP_409_CONFLICT)
        return Response(GenderCategorySerializer(category).data)


class RosterGenderMappingListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not _is_admin(request.user):
            return Response({"detail": "Only a system administrator may view roster gender mappings."}, status=status.HTTP_403_FORBIDDEN)
        return Response(RosterGenderMappingSerializer(RosterGenderMapping.objects.select_related("category", "created_by"), many=True).data)

    def post(self, request):
        if not _is_admin(request.user):
            return Response({"detail": "Only a system administrator may map roster gender values."}, status=status.HTTP_403_FORBIDDEN)
        serializer = RosterGenderMappingSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                mapping = serializer.save()
                record_audit(actor=request.user, action="dormitory.roster_gender_mapped", entity_type="RosterGenderMapping", object_id=mapping.id, metadata={"roster_value": mapping.roster_value, "category": mapping.category.code})
        except IntegrityError:
            return Response({"detail": "This roster gender value already has a mapping."}, status=status.HTTP_409_CONFLICT)
        return Response(RosterGenderMappingSerializer(mapping).data, status=status.HTTP_201_CREATED)


class RosterGenderMappingDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, mapping_id):
        if not _is_admin(request.user):
            return Response({"detail": "Only a system administrator may change roster gender mappings."}, status=status.HTTP_403_FORBIDDEN)
        try:
            with transaction.atomic():
                mapping = get_object_or_404(RosterGenderMapping.objects.select_for_update(), pk=mapping_id)
                serializer = RosterGenderMappingSerializer(mapping, data=request.data, partial=True, context={"request": request})
                serializer.is_valid(raise_exception=True)
                selected_category = serializer.validated_data.get("category")
                if selected_category is not None:
                    locked_category = get_object_or_404(
                        GenderCategory.objects.select_for_update(), pk=selected_category.pk
                    )
                    if not locked_category.is_active:
                        return Response({"category": "Select an active gender category."}, status=status.HTTP_400_BAD_REQUEST)
                    serializer.validated_data["category"] = locked_category
                mapping = serializer.save()
                record_audit(actor=request.user, action="dormitory.roster_gender_mapping_updated", entity_type="RosterGenderMapping", object_id=mapping.id, metadata={"roster_value": mapping.roster_value, "category": mapping.category.code, "is_active": mapping.is_active})
        except IntegrityError:
            return Response({"detail": "This roster gender value already has a mapping."}, status=status.HTTP_409_CONFLICT)
        return Response(RosterGenderMappingSerializer(mapping).data)


class ProctorBlockAssignmentListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not _is_admin(request.user):
            return Response({"detail": "Only a system administrator may view proctor assignments."}, status=status.HTTP_403_FORBIDDEN)
        queryset = BlockProctorAssignment.objects.select_related("block", "proctor", "assigned_by")
        active = request.query_params.get("active")
        if active in {"true", "false"}:
            queryset = queryset.filter(is_active=(active == "true"))
        return _paginate(request, queryset, BlockProctorAssignmentSerializer, self)

    def post(self, request):
        if not _is_admin(request.user):
            return Response({"detail": "Only a system administrator may assign proctors to blocks."}, status=status.HTTP_403_FORBIDDEN)
        serializer = BlockProctorAssignmentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        try:
            assignment = assign_proctor(
                block_id=values["block"].id,
                proctor_id=values["proctor"].id,
                actor=request.user,
                notes=values.get("notes", ""),
            )
        except BlockAssignmentError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response(BlockProctorAssignmentSerializer(assignment).data, status=status.HTTP_201_CREATED)


class ProctorBlockAssignmentEndView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, assignment_id):
        if not _is_admin(request.user):
            return Response({"detail": "Only a system administrator may end proctor assignments."}, status=status.HTTP_403_FORBIDDEN)
        try:
            assignment = end_proctor_assignment(assignment_id=assignment_id, actor=request.user)
        except BlockAssignmentError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response(BlockProctorAssignmentSerializer(assignment).data)
