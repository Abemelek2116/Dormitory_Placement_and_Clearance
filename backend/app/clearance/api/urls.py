from django.urls import path

from .views import (
    ClearanceDecisionView,
    ClearanceInspectionView,
    ClearancePolicyView,
    ClearanceRequestDetailView,
    ClearanceRequestListCreateView,
    ClearanceSlipView,
    PaymentVerificationListCreateView,
)

urlpatterns = [
    path("clearance/requests/", ClearanceRequestListCreateView.as_view(), name="clearance-request-list-create"),
    path("clearance/requests/<uuid:clearance_id>/", ClearanceRequestDetailView.as_view(), name="clearance-request-detail"),
    path("clearance/requests/<uuid:clearance_id>/inspection/", ClearanceInspectionView.as_view(), name="clearance-inspection"),
    path("clearance/requests/<uuid:clearance_id>/decision/", ClearanceDecisionView.as_view(), name="clearance-decision"),
    path("clearance/requests/<uuid:clearance_id>/slip/", ClearanceSlipView.as_view(), name="clearance-slip"),
    path("clearance/payment-verifications/", PaymentVerificationListCreateView.as_view(), name="clearance-payment-verifications"),
    path("clearance/policies/<uuid:academic_year_id>/", ClearancePolicyView.as_view(), name="clearance-policy"),
]
