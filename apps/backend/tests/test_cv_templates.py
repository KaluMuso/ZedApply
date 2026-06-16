"""Tests for CV templates preferences and photo upload (PR W)."""
from unittest.mock import MagicMock, patch
import pytest
from fastapi import status
from tests.conftest import FakeSupabaseQuery, FakeSupabase


class TestCvTemplates:
    def test_get_templates_no_auth(self, client):
        """Anyone can retrieve the static list of templates."""
        resp = client.get("/api/v1/cv/templates")
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert len(data) == 5
        assert data[0]["id"] == "classic"
        assert "display_name" in data[0]
        assert "preview_url" in data[0]

    def test_get_preferences_unauth(self, client):
        """Preferences require authentication."""
        resp = client.get("/api/v1/me/cv-preferences")
        assert resp.status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)

    def test_get_preferences_success(self, client, auth_headers, fake_supabase):
        """Authenticated users can retrieve their templates preferences."""
        fake_supabase.set_table(
            "users",
            FakeSupabaseQuery(data=[{
                "id": "test-user-id",
                "cv_template_preference": "modern",
                "cv_show_photo": True,
                "cv_photo_storage_path": "users/test-user-id/photo.jpg",
            }])
        )

        with patch("app.api.v1.cv_templates._generate_cv_photo_signed_url") as mock_signed:
            mock_signed.return_value = "https://fake.signed.url/photo.jpg"
            resp = client.get("/api/v1/me/cv-preferences", headers=auth_headers)

        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["cv_template_preference"] == "modern"
        assert data["cv_show_photo"] is True
        assert data["has_photo"] is True
        assert data["photo_url"] == "https://fake.signed.url/photo.jpg"

    def test_patch_preferences_success(self, client, auth_headers, fake_supabase):
        """Can update template preference and show photo toggle."""
        class UpdateFakeSupabaseQuery(FakeSupabaseQuery):
            def update(self, data):
                for k, v in data.items():
                    self._data[0][k] = v
                return self
            def select(self, *a, **kw):
                return self

        fake_supabase.set_table(
            "users",
            UpdateFakeSupabaseQuery(data=[{
                "id": "test-user-id",
                "cv_template_preference": "classic",
                "cv_show_photo": True,
                "cv_photo_storage_path": None,
            }])
        )

        resp = client.patch(
            "/api/v1/me/cv-preferences",
            headers=auth_headers,
            json={"cv_template_preference": "compact", "cv_show_photo": False},
        )

        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["cv_template_preference"] == "compact"
        assert data["cv_show_photo"] is False
        assert data["has_photo"] is False

    def test_patch_preferences_invalid_template(self, client, auth_headers):
        """Invalid template preference is rejected."""
        resp = client.patch(
            "/api/v1/me/cv-preferences",
            headers=auth_headers,
            json={"cv_template_preference": "invalid_template_id"},
        )
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_upload_photo_invalid_type(self, client, auth_headers):
        """Rejects non-image types."""
        resp = client.post(
            "/api/v1/me/cv/photo",
            headers=auth_headers,
            files={"file": ("test.txt", b"fake-text-content", "text/plain")},
        )
        assert resp.status_code == status.HTTP_415_UNSUPPORTED_MEDIA_TYPE

    def test_upload_photo_too_large(self, client, auth_headers):
        """Rejects files larger than 5 MB."""
        huge_bytes = b"0" * (5 * 1024 * 1024 + 1)
        resp = client.post(
            "/api/v1/me/cv/photo",
            headers=auth_headers,
            files={"file": ("photo.jpg", huge_bytes, "image/jpeg")},
        )
        assert resp.status_code == status.HTTP_413_REQUEST_ENTITY_TOO_LARGE

    def test_upload_photo_success(self, client, auth_headers, fake_supabase):
        """Successful photo upload stores file in bucket and saves path to users table."""
        # Setup fake select response
        select_mock = MagicMock()
        select_mock.select.return_value.eq.return_value.limit.return_value.execute.return_value.data = [{
            "cv_photo_storage_path": None
        }]
        fake_supabase.table = MagicMock(return_value=select_mock)

        resp = client.post(
            "/api/v1/me/cv/photo",
            headers=auth_headers,
            files={"file": ("photo.jpg", b"fake-image-bytes", "image/jpeg")},
        )

        assert resp.status_code == status.HTTP_200_OK
        assert resp.json()["success"] is True
        assert "users/test-user-id/photo.jpg" in resp.json()["storage_path"]

    def test_delete_photo_success(self, client, auth_headers, fake_supabase):
        """Deleting photo removes it from bucket and sets path to null in DB."""
        # Mock users select response showing existing photo
        mock_query = MagicMock()
        mock_query.select.return_value.eq.return_value.limit.return_value.execute.return_value.data = [{
            "cv_photo_storage_path": "users/test-user-id/photo.jpg"
        }]
        fake_supabase.table = MagicMock(return_value=mock_query)

        resp = client.delete("/api/v1/me/cv/photo", headers=auth_headers)

        assert resp.status_code == status.HTTP_204_NO_CONTENT
        fake_supabase.storage.from_().remove.assert_called_with(["users/test-user-id/photo.jpg"])

    def test_preview_html_unauth(self, client):
        """Previewing requires auth."""
        resp = client.get("/api/v1/cv/generations/some-gen-id/preview-html")
        assert resp.status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)

    def test_preview_html_success(self, client, auth_headers, fake_supabase):
        """Authenticated owner can preview CV in HTML format."""
        # Mock cv_generations table query
        mock_gen_query = MagicMock()
        mock_gen_query.select.return_value.eq.return_value.limit.return_value.execute.return_value.data = [{
            "id": "some-gen-id",
            "user_id": "test-user-id",
            "job_title": "Software Engineer",
            "metadata": {
                "sections": {
                    "personal_details": {"full_name": "Chileshe Mwamba"},
                    "summary": "Experienced engineer.",
                    "work_experience": [],
                    "education": [],
                    "skills": ["React", "FastAPI"],
                }
            }
        }]

        # Mock users table query
        mock_user_query = MagicMock()
        mock_user_query.select.return_value.eq.return_value.limit.return_value.execute.return_value.data = [{
            "full_name": "Chileshe Mwamba",
            "email": "chileshe@domain.zm",
            "phone": "+260971234567",
            "location": "Lusaka",
            "cv_template_preference": "modern",
            "cv_show_photo": False,
            "cv_photo_storage_path": None,
        }]

        # Mock user_skills table query
        mock_skills_query = MagicMock()
        mock_skills_query.select.return_value.eq.return_value.execute.return_value.data = [
            {"skills": {"name": "React"}},
            {"skills": {"name": "FastAPI"}},
        ]

        def table_selector(name):
            if name == "cv_generations":
                return mock_gen_query
            elif name == "users":
                return mock_user_query
            elif name == "user_skills":
                return mock_skills_query
            return MagicMock()

        fake_supabase.table = table_selector

        resp = client.get("/api/v1/cv/generations/some-gen-id/preview-html", headers=auth_headers)
        assert resp.status_code == status.HTTP_200_OK
        assert "text/html" in resp.headers["content-type"]
        assert "Chileshe Mwamba" in resp.text

    def test_preview_pdf_success(self, client, auth_headers, fake_supabase):
        """Authenticated owner can compile and download CV in PDF format."""
        # Mock table calls
        mock_gen_query = MagicMock()
        mock_gen_query.select.return_value.eq.return_value.limit.return_value.execute.return_value.data = [{
            "id": "some-gen-id",
            "user_id": "test-user-id",
            "job_title": "Software Engineer",
            "metadata": {
                "sections": {
                    "personal_details": {"full_name": "Chileshe Mwamba"},
                    "summary": "Experienced engineer.",
                    "work_experience": [],
                    "education": [],
                    "skills": ["React", "FastAPI"],
                }
            }
        }]

        mock_user_query = MagicMock()
        mock_user_query.select.return_value.eq.return_value.limit.return_value.execute.return_value.data = [{
            "full_name": "Chileshe Mwamba",
            "email": "chileshe@domain.zm",
            "phone": "+260971234567",
            "location": "Lusaka",
            "cv_template_preference": "modern",
            "cv_show_photo": False,
            "cv_photo_storage_path": None,
        }]

        mock_skills_query = MagicMock()
        mock_skills_query.select.return_value.eq.return_value.execute.return_value.data = [
            {"skills": {"name": "React"}},
            {"skills": {"name": "FastAPI"}},
        ]

        def table_selector(name):
            if name == "cv_generations":
                return mock_gen_query
            elif name == "users":
                return mock_user_query
            elif name == "user_skills":
                return mock_skills_query
            return MagicMock()

        fake_supabase.table = table_selector

        with patch("app.api.v1.cv_templates.render_cv_pdf") as mock_pdf:
            mock_pdf.return_value = b"%PDF-1.4 fake PDF data"
            resp = client.get("/api/v1/cv/generations/some-gen-id/preview-pdf", headers=auth_headers)

        assert resp.status_code == status.HTTP_200_OK
        assert resp.headers["content-type"] == "application/pdf"
        assert resp.content == b"%PDF-1.4 fake PDF data"
