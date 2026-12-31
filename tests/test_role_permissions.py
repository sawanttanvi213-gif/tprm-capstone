
"""Regression tests for authentication and role-based permissions."""

import unittest
import test_dashboard


class RolePermissionTests(unittest.TestCase):

    def setUp(self):
        # Reuse the existing temporary test database and Flask application.
        self.fixture = test_dashboard.DashboardTests(
            "test_dashboard_requires_login"
        )
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)

        self.app = self.fixture.app

    def login(self, email):
        return self.fixture.login(email)

    def test_anonymous_user_redirected_to_login(self):
        client = self.app.test_client()
        response = client.get("/questionnaires/")

        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_anonymous_api_request_returns_401(self):
        client = self.app.test_client()
        response = client.get("/workflow/api")

        self.assertEqual(response.status_code, 401)

    def test_submitter_cannot_access_reviews(self):
        client = self.login("submitter@example.test")
        response = client.get("/reviews/1")

        self.assertEqual(response.status_code, 403)

    def test_reviewer_cannot_access_questionnaire_builder(self):
        client = self.login("reviewer@example.test")
        response = client.get("/questionnaires/")

        self.assertEqual(response.status_code, 403)

    def test_manager_cannot_access_user_management(self):
        client = self.login("manager@example.test")
        response = client.get("/users/")

        self.assertEqual(response.status_code, 403)

    def test_admin_can_view_questionnaires(self):
        client = self.login("admin@example.test")
        response = client.get("/questionnaires/")

        self.assertEqual(response.status_code, 200)

    def test_admin_cannot_modify_questionnaire_templates(self):
        client = self.login("admin@example.test")
        response = client.post(
            "/questionnaires/api/templates",
            json={"template_name": "Unauthorized Template"}
        )

        self.assertEqual(response.status_code, 403)


if __name__ == "__main__":
    unittest.main()

