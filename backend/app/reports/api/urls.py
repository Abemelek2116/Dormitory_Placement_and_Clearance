from django.urls import path

from .views import ClearanceReportView, DashboardView, OccupancyReportView, PlacementReportView

urlpatterns = [
    path("dashboard/", DashboardView.as_view(), name="role-dashboard"),
    path("reports/occupancy/", OccupancyReportView.as_view(), name="occupancy-report"),
    path("reports/placements/", PlacementReportView.as_view(), name="placement-report"),
    path("reports/clearance/", ClearanceReportView.as_view(), name="clearance-report"),
]
