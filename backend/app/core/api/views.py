"""Public bootstrap and operational health endpoints; no private data is exposed."""

import logging

from django.db import DatabaseError, connection
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

logger = logging.getLogger(__name__)


@api_view(["GET"])
@permission_classes([AllowAny])
def health_check(_request):
    """Report application and database reachability for local setup verification."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        database_status = "ok"
    except DatabaseError:
        logger.exception("Database health check failed.")
        database_status = "unavailable"

    overall_status = "ok" if database_status == "ok" else "degraded"
    response_status = 200 if overall_status == "ok" else 503
    return Response(
        {
            "status": overall_status,
            "application": "ok",
            "database": database_status,
        },
        status=response_status,
    )


@ensure_csrf_cookie
def csrf_bootstrap(request):
    """Set a CSRF cookie and return a masked token for same-origin React requests."""
    if request.method != "GET":
        return JsonResponse({"detail": "Method not allowed."}, status=405)
    response = JsonResponse({"csrfToken": get_token(request)})
    response["Cache-Control"] = "no-store"
    return response
