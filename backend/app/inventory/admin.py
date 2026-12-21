from django.contrib import admin

from .models import DamageRecord, InventoryItem, IssuedItem, ItemReturn


class ReadOnlyInventoryAdmin(admin.ModelAdmin):
    """Prevent admin-site mutations from bypassing inventory service rules."""

    def get_readonly_fields(self, request, obj=None):
        return tuple(field.name for field in self.model._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(InventoryItem)
class InventoryItemAdmin(ReadOnlyInventoryAdmin):
    list_display = ("code", "name", "must_return", "is_active", "updated_at")
    list_filter = ("must_return", "is_active")
    search_fields = ("code", "name")


@admin.register(IssuedItem)
class IssuedItemAdmin(ReadOnlyInventoryAdmin):
    list_display = ("item", "assignment", "quantity", "issued_by", "issued_at")
    list_filter = ("item", "issued_at")
    search_fields = ("assignment__student__official_record__student_id", "item__name")


@admin.register(ItemReturn)
class ItemReturnAdmin(ReadOnlyInventoryAdmin):
    list_display = ("issued_item", "quantity", "received_by", "returned_at")


@admin.register(DamageRecord)
class DamageRecordAdmin(ReadOnlyInventoryAdmin):
    list_display = ("issued_item", "damage_type", "quantity", "recorded_by", "created_at")
    list_filter = ("damage_type", "created_at")
