"""Root URL configuration."""

from django.contrib import admin
from django.urls import include, path, re_path
from django.views.generic import TemplateView

from apps.accounts.api.views import StaffAccountDetailView, StaffAccountListCreateView
from apps.audit.api.views import RecentAuditEventsView
from apps.core.api.views import csrf_bootstrap, health_check

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/health/", health_check, name="api-health"),
    path("api/v1/auth/csrf/", csrf_bootstrap, name="api-csrf-bootstrap"),
    path("api/v1/auth/", include("apps.accounts.api.urls")),
    path("api/v1/", include("apps.students.api.urls")),
    path("api/v1/", include("apps.dormitories.api.urls")),
    path("api/v1/", include("apps.placements.api.urls")),
    path("api/v1/", include("apps.inventory.api.urls")),
    path("api/v1/", include("apps.clearance.api.urls")),
    path("api/v1/", include("apps.reports.api.urls")),
    path("api/v1/", include("apps.notifications.api.urls")),
    path("api/v1/admin/staff/", StaffAccountListCreateView.as_view(), name="staff-list-create"),
    path("api/v1/admin/staff/<uuid:pk>/", StaffAccountDetailView.as_view(), name="staff-detail"),
    path("api/v1/admin/audit/", RecentAuditEventsView.as_view(), name="audit-recent"),
        # React frontend fallback.
    # Keep this as the final URL pattern.
    re_path(
        r"^(?!api/|admin/|static/).*",
        TemplateView.as_view(
            template_name="index.html"
        ),
        name="frontend",
    ),
]
