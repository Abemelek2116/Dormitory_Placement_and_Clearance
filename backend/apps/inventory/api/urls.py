from django.urls import path

from .views import (
    DamageRecordListCreateView,
    InventoryIssueListCreateView,
    InventoryItemTypeDetailView,
    InventoryItemTypeListCreateView,
    ItemReturnListCreateView,
)

urlpatterns = [
    path("inventory/item-types/", InventoryItemTypeListCreateView.as_view(), name="inventory-item-type-list-create"),
    path("inventory/item-types/<uuid:item_id>/", InventoryItemTypeDetailView.as_view(), name="inventory-item-type-detail"),
    path("inventory/issues/", InventoryIssueListCreateView.as_view(), name="inventory-issue-list-create"),
    path("inventory/returns/", ItemReturnListCreateView.as_view(), name="inventory-return-list-create"),
    path("inventory/damages/", DamageRecordListCreateView.as_view(), name="inventory-damage-list-create"),
]
