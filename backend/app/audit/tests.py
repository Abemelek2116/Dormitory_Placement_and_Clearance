from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.accounts.models import User, UserRole
from apps.audit.models import AuditLog
from apps.audit.services import record_audit


class AuditLogTests(TestCase):
    def test_audit_event_is_created_with_actor_and_metadata(self):
        user = User.objects.create_user(
            username="admin", password="Audit-Strong-Pass-947!", role=UserRole.SYSTEM_ADMIN
        )
        event = record_audit(
            actor=user,
            action="test.action",
            entity_type="TestEntity",
            object_id="record-1",
            metadata={"result": "created"},
        )
        self.assertEqual(AuditLog.objects.count(), 1)
        self.assertEqual(event.actor, user)
        self.assertEqual(event.metadata["result"], "created")

    def test_audit_event_is_append_only(self):
        event = AuditLog.objects.create(
            action="test.action", entity_type="TestEntity", object_id="record-1"
        )
        event.action = "changed"
        with self.assertRaises(ValidationError):
            event.save()
