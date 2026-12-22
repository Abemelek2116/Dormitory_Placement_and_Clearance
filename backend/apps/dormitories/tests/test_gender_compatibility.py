from django.test import TestCase

from apps.accounts.models import User, UserRole
from apps.dormitories.models import Bed, DormitoryBlock, GenderCategory, RosterGenderMapping, Room
from apps.dormitories.services.gender_compatibility import (
    check_bed_gender_compatibility,
    resolve_roster_gender_category,
)


class GenderCompatibilityServiceTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="gender-admin", password="SafeTestPassword!2026", role=UserRole.SYSTEM_ADMIN
        )
        self.category_a = GenderCategory.objects.create(code="demo-a", name="Demo category A")
        self.category_b = GenderCategory.objects.create(code="demo-b", name="Demo category B")
        self.block = DormitoryBlock.objects.create(code="GENDER-A", name="Gender Test Block")
        self.block.compatible_gender_categories.add(self.category_a)
        self.room = Room.objects.create(block=self.block, room_number="01")
        self.bed = Bed.objects.create(room=self.room, bed_label="01")
        RosterGenderMapping.objects.create(
            roster_value="Official-Value-A", category=self.category_a, created_by=self.admin
        )

    def test_roster_mapping_is_case_insensitive_and_trimmed(self):
        category = resolve_roster_gender_category("  official-value-a  ")
        self.assertEqual(category, self.category_a)

    def test_unmapped_roster_value_fails_closed(self):
        allowed, reason = check_bed_gender_compatibility(bed=self.bed, roster_gender_value="Unknown")
        self.assertFalse(allowed)
        self.assertIn("no active university-approved mapping", reason)

    def test_block_compatibility_is_mandatory(self):
        allowed, _reason = check_bed_gender_compatibility(
            bed=self.bed, roster_gender_value="Official-Value-A"
        )
        self.assertTrue(allowed)

        self.block.compatible_gender_categories.clear()
        allowed, _reason = check_bed_gender_compatibility(
            bed=self.bed, roster_gender_value="Official-Value-A"
        )
        self.assertFalse(allowed)

    def test_deactivated_room_override_category_does_not_restore_block_compatibility(self):
        self.block.compatible_gender_categories.add(self.category_b)
        self.room.compatible_gender_categories.add(self.category_b)
        self.category_b.is_active = False
        self.category_b.save(update_fields=["is_active", "updated_at"])

        allowed, reason = check_bed_gender_compatibility(
            bed=self.bed, roster_gender_value="Official-Value-A"
        )
        self.assertFalse(allowed)
        self.assertIn("not configured as compatible", reason)

    def test_room_override_can_only_narrow_block_compatibility(self):
        self.room.compatible_gender_categories.add(self.category_b)
        allowed, reason = check_bed_gender_compatibility(
            bed=self.bed, roster_gender_value="Official-Value-A"
        )
        self.assertFalse(allowed)
        self.assertIn("not configured as compatible", reason)
