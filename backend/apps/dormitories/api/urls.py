from django.urls import path

from .views import (
    BedDetailView,
    BedListCreateView,
    DormitoryBlockDetailView,
    DormitoryBlockListCreateView,
    GenderCategoryDetailView,
    GenderCategoryListCreateView,
    ProctorBlockAssignmentEndView,
    ProctorBlockAssignmentListCreateView,
    RosterGenderMappingDetailView,
    RosterGenderMappingListCreateView,
    RoomDetailView,
    RoomListCreateView,
)

urlpatterns = [
    path("dormitories/blocks/", DormitoryBlockListCreateView.as_view(), name="dormitory-block-list"),
    path("dormitories/blocks/<uuid:block_id>/", DormitoryBlockDetailView.as_view(), name="dormitory-block-detail"),
    path("dormitories/rooms/", RoomListCreateView.as_view(), name="dormitory-room-list"),
    path("dormitories/rooms/<uuid:room_id>/", RoomDetailView.as_view(), name="dormitory-room-detail"),
    path("dormitories/beds/", BedListCreateView.as_view(), name="dormitory-bed-list"),
    path("dormitories/beds/<uuid:bed_id>/", BedDetailView.as_view(), name="dormitory-bed-detail"),
    path("dormitories/gender-categories/", GenderCategoryListCreateView.as_view(), name="gender-category-list"),
    path("dormitories/gender-categories/<uuid:category_id>/", GenderCategoryDetailView.as_view(), name="gender-category-detail"),
    path("admin/roster-gender-mappings/", RosterGenderMappingListCreateView.as_view(), name="roster-gender-mapping-list"),
    path("admin/roster-gender-mappings/<uuid:mapping_id>/", RosterGenderMappingDetailView.as_view(), name="roster-gender-mapping-detail"),
    path("admin/proctor-assignments/", ProctorBlockAssignmentListCreateView.as_view(), name="proctor-assignment-list"),
    path("admin/proctor-assignments/<uuid:assignment_id>/end/", ProctorBlockAssignmentEndView.as_view(), name="proctor-assignment-end"),
]
