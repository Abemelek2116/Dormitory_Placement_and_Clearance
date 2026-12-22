from django.urls import path

from .views import (
    RegistrationRequestDecisionView,
    RegistrationRequestListView,
    OfficialStudentRecordListView,
    OfficialStudentRecordCorrectionView,
    RegistrationStatusView,
    RosterImportCommitView,
    RosterImportDetailView,
    RosterImportInspectView,
    RosterImportListCreateView,
    RosterImportRejectedView,
    RosterImportTemplateView,
    StudentRegistrationView,
    StudentSelfProfileView,
)

urlpatterns = [
    path("registration/", StudentRegistrationView.as_view(), name="student-registration"),
    path("registration/status/<uuid:reference>/", RegistrationStatusView.as_view(), name="registration-status"),
    path("students/me/", StudentSelfProfileView.as_view(), name="student-self-profile"),
    path("admin/roster-imports/inspect/", RosterImportInspectView.as_view(), name="roster-import-inspect"),
    path("admin/roster-imports/template/", RosterImportTemplateView.as_view(), name="roster-import-template"),
    path("admin/roster-imports/", RosterImportListCreateView.as_view(), name="roster-import-list-create"),
    path("admin/roster-imports/<uuid:batch_id>/", RosterImportDetailView.as_view(), name="roster-import-detail"),
    path("admin/roster-imports/<uuid:batch_id>/commit/", RosterImportCommitView.as_view(), name="roster-import-commit"),
    path("admin/roster-imports/<uuid:batch_id>/rejected/", RosterImportRejectedView.as_view(), name="roster-import-rejected"),
    path("admin/official-students/", OfficialStudentRecordListView.as_view(), name="official-student-list"),
    path("admin/official-students/<uuid:record_id>/", OfficialStudentRecordCorrectionView.as_view(), name="official-student-correction"),
    path("admin/registration-requests/", RegistrationRequestListView.as_view(), name="registration-request-list"),
    path("admin/registration-requests/<uuid:request_id>/decision/", RegistrationRequestDecisionView.as_view(), name="registration-request-decision"),
]
