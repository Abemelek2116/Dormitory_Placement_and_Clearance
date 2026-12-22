from django.urls import path

from .views import (
    AcademicYearListCreateView,
    AssignmentListView,
    EligibleStudentsView,
    ManualPlacementView,
    MyPlacementView,
    PlacementEligibleBedsView,
    PlacementPreviewView,
    PlacementRuleView,
    PlacementRunCommitView,
    PlacementRunDetailView,
    PlacementRunListView,
    PlacementRunResultsView,
    TransferDecisionView,
    TransferOptionsView,
    TransferRequestListCreateView,
)

urlpatterns = [
    path("placements/academic-years/", AcademicYearListCreateView.as_view(), name="academic-year-list-create"),
    path("placements/rules/<uuid:academic_year_id>/", PlacementRuleView.as_view(), name="placement-rules"),
    path("placements/eligible-students/", EligibleStudentsView.as_view(), name="placement-eligible-students"),
    path("placements/eligible-beds/", PlacementEligibleBedsView.as_view(), name="placement-eligible-beds"),
    path("placements/previews/", PlacementPreviewView.as_view(), name="placement-preview"),
    path("placements/runs/", PlacementRunListView.as_view(), name="placement-run-list"),
    path("placements/runs/<uuid:run_id>/", PlacementRunDetailView.as_view(), name="placement-run-detail"),
    path("placements/runs/<uuid:run_id>/results/", PlacementRunResultsView.as_view(), name="placement-run-results"),
    path("placements/runs/<uuid:run_id>/commit/", PlacementRunCommitView.as_view(), name="placement-run-commit"),
    path("placements/manual/", ManualPlacementView.as_view(), name="manual-placement"),
    path("placements/assignments/", AssignmentListView.as_view(), name="placement-assignment-list"),
    path("placements/my/", MyPlacementView.as_view(), name="my-placement"),
    path("placements/transfer-options/", TransferOptionsView.as_view(), name="transfer-options"),
    path("transfers/", TransferRequestListCreateView.as_view(), name="transfer-request-list-create"),
    path("transfers/<uuid:transfer_id>/decision/", TransferDecisionView.as_view(), name="transfer-decision"),
]
