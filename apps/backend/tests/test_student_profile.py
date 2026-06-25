"""Tests for GET/PATCH /me/student-profile."""
from tests.conftest import FakeSupabaseQuery


class TestStudentProfile:
    def test_get_student_profile(self, client, auth_headers, fake_supabase):
        fake_supabase.set_table(
            "users",
            FakeSupabaseQuery(
                data=[
                    {
                        "id": "user-1",
                        "is_student": False,
                        "student_verification_status": None,
                        "student_onboarding_completed": False,
                        "university_id": None,
                        "study_field": None,
                        "year_of_study": None,
                        "expected_graduation_date": None,
                        "universities": None,
                    }
                ]
            ),
        )
        resp = client.get("/api/v1/me/student-profile", headers=auth_headers)
        assert resp.status_code == 200, resp.text
        assert resp.json()["student_onboarding_completed"] is False

    def test_mark_not_a_student(self, client, auth_headers, fake_supabase):
        table = FakeSupabaseQuery(
            data=[
                {
                    "id": "user-1",
                    "is_student": False,
                    "student_verification_status": None,
                    "student_onboarding_completed": True,
                    "university_id": None,
                    "study_field": None,
                    "year_of_study": None,
                    "expected_graduation_date": None,
                    "universities": None,
                }
            ]
        )
        fake_supabase.set_table("users", table)
        resp = client.patch(
            "/api/v1/me/student-profile",
            headers=auth_headers,
            json={"is_student": False, "student_onboarding_completed": True},
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["is_student"] is False
        assert resp.json()["student_onboarding_completed"] is True

    def test_student_profile_requires_auth(self, client):
        resp = client.get("/api/v1/me/student-profile")
        assert resp.status_code in (401, 403)
