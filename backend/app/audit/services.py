from apps.audit.models import AuditLog


def record_audit(*, actor, action: str, entity_type: str, object_id: str = "", metadata: dict | None = None):
    """Persist a small, non-secret audit event in the caller's transaction."""
    return AuditLog.objects.create(
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        action=action,
        entity_type=entity_type,
        object_id=str(object_id or ""),
        metadata=metadata or {},
    )
