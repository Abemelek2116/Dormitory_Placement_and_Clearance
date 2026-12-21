from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsSystemAdministrator
from apps.audit.models import AuditLog


class RecentAuditEventsView(APIView):
    permission_classes = [IsSystemAdministrator]

    def get(self, request):
        queryset = AuditLog.objects.select_related("actor").order_by("-created_at")
        action = request.query_params.get("action", "").strip()
        if action:
            queryset = queryset.filter(action__icontains=action)
        events = queryset[:100]
        return Response([
            {
                "id": str(event.id),
                "actor": event.actor.username if event.actor else "System / anonymous",
                "action": event.action,
                "entity_type": event.entity_type,
                "object_id": event.object_id,
                "metadata": event.metadata,
                "created_at": event.created_at,
            }
            for event in events
        ])
