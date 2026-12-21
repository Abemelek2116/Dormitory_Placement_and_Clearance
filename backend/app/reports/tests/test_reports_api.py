from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.reports.api.views import _safe_csv_cell
from apps.placements.models import AcademicYear

User = get_user_model()


class ReportsPermissionTests(TestCase):
    def setUp(self):
        self.student = User.objects.create_user(username="report-student", password="ExamplePass123!", role="STUDENT")
        self.coordinator = User.objects.create_user(username="report-coordinator", password="ExamplePass123!", role="COORDINATOR")
        self.client = APIClient()

    def test_student_cannot_access_occupancy_report(self):
        self.client.force_authenticate(self.student)
        response = self.client.get("/api/v1/reports/occupancy/")
        self.assertEqual(response.status_code, 403)

    def test_student_cannot_access_placement_report(self):
        self.client.force_authenticate(self.student)
        response = self.client.get("/api/v1/reports/placements/")
        self.assertEqual(response.status_code, 403)

    def test_coordinator_can_open_empty_occupancy_report(self):
        self.client.force_authenticate(self.coordinator)
        response = self.client.get("/api/v1/reports/occupancy/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 0)

    def test_student_cannot_access_clearance_report(self):
        self.client.force_authenticate(self.student)
        response = self.client.get("/api/v1/reports/clearance/")
        self.assertEqual(response.status_code, 403)

    def test_invalid_block_filter_is_rejected(self):
        self.client.force_authenticate(self.coordinator)
        response = self.client.get("/api/v1/reports/occupancy/?block=not-a-uuid")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "INVALID_IDENTIFIER")

    def test_invalid_occupancy_level_is_rejected(self):
        self.client.force_authenticate(self.coordinator)
        response = self.client.get("/api/v1/reports/occupancy/?level=floor")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "INVALID_LEVEL")

    def test_arbitrary_orm_ordering_is_rejected(self):
        self.client.force_authenticate(self.coordinator)
        response = self.client.get("/api/v1/reports/occupancy/?ordering=secret__password")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "INVALID_ORDERING")

    def test_proctor_can_read_academic_year_labels_for_report_filters(self):
        proctor = User.objects.create_user(username="report-proctor", password="ExamplePass123!", role="PROCTOR")
        AcademicYear.objects.create(name="Demo 2026 E.C.")
        self.client.force_authenticate(proctor)
        response = self.client.get("/api/v1/placements/academic-years/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)

    def test_dashboard_rejects_unknown_academic_year(self):
        self.client.force_authenticate(self.coordinator)
        response = self.client.get("/api/v1/dashboard/?academic_year=00000000-0000-0000-0000-000000000001")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.data["code"], "ACADEMIC_YEAR_NOT_FOUND")

    def test_dashboard_is_authenticated(self):
        response = self.client.get("/api/v1/dashboard/")
        self.assertIn(response.status_code, (401, 403))

    def test_csv_formula_payload_is_neutralized(self):
        self.assertEqual(_safe_csv_cell("=HYPERLINK(\"https://example.invalid\")"), "'=HYPERLINK(\"https://example.invalid\")")
        self.assertEqual(_safe_csv_cell("  @SUM(A1:A2)"), "'  @SUM(A1:A2)")
        self.assertEqual(_safe_csv_cell("Adigrat University"), "Adigrat University")
