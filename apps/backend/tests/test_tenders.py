"""Tests for tenders routes."""
from unittest.mock import AsyncMock, MagicMock, patch
from tests.conftest import FakeSupabaseQuery


class TestTendersMatches:
    def test_get_tenders_matches_unauthenticated(self, client):
        """Should return 401 or 403 when no auth headers are provided."""
        resp = client.get("/api/v1/tenders/matches")
        assert resp.status_code in (401, 403)

    @patch("app.api.v1.tenders.generate_embedding", new_callable=AsyncMock)
    def test_get_tenders_matches_profile_not_found(
        self, mock_embed, client, auth_headers, fake_supabase
    ):
        """Should return 404 when user has no business profile."""
        fake_supabase.set_table("business_profiles", FakeSupabaseQuery(data=[]))
        resp = client.get("/api/v1/tenders/matches", headers=auth_headers)
        assert resp.status_code == 404
        assert "Business profile not found" in resp.json()["detail"]

    @patch("app.api.v1.tenders.generate_embedding", new_callable=AsyncMock)
    def test_get_tenders_matches_success(
        self, mock_embed, client, auth_headers, fake_supabase
    ):
        """Should return matching tenders list on success."""
        mock_embed.return_value = [0.1] * 768
        
        # Mock profile
        fake_supabase.set_table(
            "business_profiles",
            FakeSupabaseQuery(
                data=[
                    {
                        "id": "test-user-id",
                        "company_name": "SME Builders Ltd",
                        "phone_number": "+260971234567",
                        "industry_tags": ["construction"],
                        "operating_provinces": ["Lusaka"],
                        "company_bio": "We build roads and bridges.",
                    }
                ]
            ),
        )

        # Mock the RPC call for match_tenders
        mock_rpc = MagicMock()
        mock_rpc.return_value.execute.return_value.data = [
            {
                "tender_id": "tender-1",
                "procuring_entity": "Ministry of Infrastructure",
                "title": "Lusaka Road Rehabilitation",
                "similarity": 0.82,
                "final_score": 78.5,
                "category": "Works",
                "province": "Lusaka",
                "closing_date": "2026-07-01T12:00:00Z",
                "source_url": "https://gppa.org.zm/tender/1",
                "requirements": "Grade 1 NCC certificate required.",
            }
        ]

        with patch.object(fake_supabase, "rpc", mock_rpc):
            resp = client.get("/api/v1/tenders/matches", headers=auth_headers)
            assert resp.status_code == 200
            data = resp.json()
            assert len(data) == 1
            assert data[0]["tender_id"] == "tender-1"
            assert data[0]["procuring_entity"] == "Ministry of Infrastructure"
            assert data[0]["final_score"] == 78.5
            # Card-render fields must be forwarded verbatim from the RPC.
            # These are produced by match_tenders (migration 136); the frontend
            # match card renders them and would otherwise show "Invalid Date".
            assert data[0]["category"] == "Works"
            assert data[0]["province"] == "Lusaka"
            assert data[0]["closing_date"] == "2026-07-01T12:00:00Z"
            assert data[0]["requirements"] == "Grade 1 NCC certificate required."
            assert data[0]["source_url"] == "https://gppa.org.zm/tender/1"


class TestTendersIngest:
    def test_ingest_tenders_unauthenticated(self, client):
        """Should return 401 when no auth header is provided."""
        resp = client.post("/api/v1/tenders/ingest", json={"tenders": []})
        assert resp.status_code == 401

    @patch("app.api.v1.tenders.generate_embedding", new_callable=AsyncMock)
    def test_ingest_tenders_success(
        self, mock_embed, client, fake_supabase
    ):
        """Should successfully ingest a new tender."""
        mock_embed.return_value = [0.2] * 768
        
        from app.core.config import get_settings
        settings = get_settings()
        # Override settings ingest API key
        settings.ingest_api_key = "test-ingest-key"
        headers = {"X-INGEST-API-KEY": "test-ingest-key"}

        # First query (duplicate check) returns empty data
        # Insert metadata returns mock tender
        # Insert embedding returns mock embedding
        fake_supabase.set_table("tenders", FakeSupabaseQuery(data=[]))
        fake_supabase.set_table("tender_embeddings", FakeSupabaseQuery(data=[]))

        payload = {
            "tenders": [
                {
                    "procuring_entity": "ZESCO",
                    "title": "Substation Equipment Supply",
                    "category": "Goods",
                    "description": "Supply of heavy-duty substation parts.",
                    "requirements": "Minimum 5 years OEM representation.",
                    "closing_date": "2026-08-15T12:00:00Z",
                    "province": "Lusaka",
                    "source_url": "https://gppa.org.zm/tender/substation",
                }
            ]
        }

        # We need to simulate:
        # 1. select.eq.eq.eq returns empty
        # 2. insert returns the created tender dict with id
        # Let's mock the methods on the returned query or use set_table with customized FakeSupabaseQuery
        mock_query = MagicMock()
        mock_query.select.return_value.eq.return_value.eq.return_value.eq.return_value.execute.return_value.data = []
        mock_query.insert.return_value.execute.return_value.data = [{"id": "tender-123"}]
        
        mock_embed_query = MagicMock()
        mock_embed_query.insert.return_value.execute.return_value.data = [{"id": "embedding-123"}]

        def table_side_effect(name):
            if name == "tenders":
                return mock_query
            elif name == "tender_embeddings":
                return mock_embed_query
            return FakeSupabaseQuery()

        with patch.object(fake_supabase, "table", side_effect=table_side_effect):
            resp = client.post("/api/v1/tenders/ingest", json=payload, headers=headers)
            assert resp.status_code == 200
            res_json = resp.json()
            assert res_json["ingested"] == 1
            assert res_json["duplicates"] == 0
            assert len(res_json["errors"]) == 0

    @patch("app.api.v1.tenders.generate_embedding", new_callable=AsyncMock)
    def test_ingest_tenders_duplicate(
        self, mock_embed, client, fake_supabase
    ):
        """Should skip duplicate tender and increment duplicate count."""
        from app.core.config import get_settings
        settings = get_settings()
        settings.ingest_api_key = "test-ingest-key"
        headers = {"X-INGEST-API-KEY": "test-ingest-key"}

        payload = {
            "tenders": [
                {
                    "procuring_entity": "ZESCO",
                    "title": "Substation Equipment Supply",
                    "category": "Goods",
                    "description": "Supply of heavy-duty substation parts.",
                    "requirements": "Minimum 5 years OEM representation.",
                    "closing_date": "2026-08-15T12:00:00Z",
                    "province": "Lusaka",
                    "source_url": "https://gppa.org.zm/tender/substation",
                }
            ]
        }

        # Simulate select finding a match
        mock_query = MagicMock()
        mock_query.select.return_value.eq.return_value.eq.return_value.eq.return_value.execute.return_value.data = [{"id": "existing-123"}]

        with patch.object(fake_supabase, "table", return_value=mock_query):
            resp = client.post("/api/v1/tenders/ingest", json=payload, headers=headers)
            assert resp.status_code == 200
            res_json = resp.json()
            assert res_json["ingested"] == 0
            assert res_json["duplicates"] == 1
            assert len(res_json["errors"]) == 0
            mock_embed.assert_not_called()


class TestTenderPublicPreview:
    def test_get_tender_public_preview_success(self, client, fake_supabase):
        fake_supabase.set_table(
            "tenders",
            FakeSupabaseQuery(
                data=[
                    {
                        "id": "tender-123",
                        "title": "Supply of office furniture",
                        "procuring_entity": "Ministry of Health",
                        "procuring_entity_verified": True,
                        "reference_number": "MOH/2026/01",
                        "category": "Goods",
                        "sector": "Health",
                        "province": "Lusaka",
                        "closing_date": "2026-07-01T00:00:00Z",
                        "description": "Procurement of desks and chairs.",
                        "scope_of_work": "Deliver to Lusaka HQ.",
                        "authenticity_status": "verified",
                        "source_url": "https://example.com/tender",
                        "is_active": True,
                    }
                ]
            ),
        )

        resp = client.get("/api/v1/tenders/tender-123/public")
        assert resp.status_code == 200
        body = resp.json()
        assert body["title"] == "Supply of office furniture"
        assert body["procuring_entity"] == "Ministry of Health"
        assert "contact_email" not in body
        assert "document_urls" not in body

    def test_get_tender_public_preview_not_found(self, client, fake_supabase):
        fake_supabase.set_table("tenders", FakeSupabaseQuery(data=[]))
        resp = client.get("/api/v1/tenders/missing/public")
        assert resp.status_code == 404


def _full_tender_row(**overrides) -> dict:
    row = {
        "id": "tender-9",
        "title": "Supply of Solar Panels",
        "procuring_entity": "Rural Electrification Authority",
        "procuring_entity_verified": False,
        "reference_number": "REA/2026/017",
        "category": "Goods",
        "sector": "Energy",
        "tender_type": "Open",
        "funding_source": "GRZ",
        "description": "400W panels for rural clinics.",
        "requirements": "ZABS certification.",
        "scope_of_work": "Supply and deliver.",
        "eligibility_criteria": "Registered suppliers only.",
        "evaluation_criteria": "Lowest evaluated bid.",
        "bid_security_amount_ngwee": 500000,
        "bid_security_currency": "ZMW",
        "document_fee_ngwee": 50000,
        "estimated_value_min_ngwee": None,
        "estimated_value_max_ngwee": None,
        "closing_date": "2026-08-15T00:00:00Z",
        "opening_date": None,
        "pre_bid_meeting_at": None,
        "province": "Eastern",
        "source_url": "https://rea.org.zm/tender.pdf",
        "contact_name": "Procurement Officer",
        "contact_email": "procurement@rea.org.zm",
        "contact_phone": "+260971234500",
        "document_urls": [{"name": "Bidding Document", "url": "https://x/1.pdf"}],
        "authenticity_status": "verified",
        "authenticity_verified_at": None,
        "authenticity_notes": None,
        "is_active": True,
    }
    row.update(overrides)
    return row


def _user_row(**overrides) -> dict:
    row = {
        "id": "test-user-id",
        "phone": "+260971234567",
        "role": "user",
        "last_active_at": None,
        "subscription_tier": None,
        "subscription_expires_at": None,
    }
    row.update(overrides)
    return row


class TestTenderDetailGating:
    def test_detail_hides_fraudulent_from_regular_user(
        self, client, auth_headers, fake_supabase
    ):
        """service_role bypasses RLS — the endpoint itself must 404
        suspicious/fraudulent rows for non-admins (migration 124 contract)."""
        fake_supabase.set_table("users", FakeSupabaseQuery(data=[_user_row()]))
        fake_supabase.set_table(
            "tenders",
            FakeSupabaseQuery(data=[_full_tender_row(authenticity_status="fraudulent")]),
        )
        resp = client.get("/api/v1/tenders/tender-9", headers=auth_headers)
        assert resp.status_code == 404

    def test_detail_hides_inactive_from_regular_user(
        self, client, auth_headers, fake_supabase
    ):
        fake_supabase.set_table("users", FakeSupabaseQuery(data=[_user_row()]))
        fake_supabase.set_table(
            "tenders", FakeSupabaseQuery(data=[_full_tender_row(is_active=False)])
        )
        resp = client.get("/api/v1/tenders/tender-9", headers=auth_headers)
        assert resp.status_code == 404

    def test_detail_admin_still_sees_flagged_row(
        self, client, auth_headers, fake_supabase
    ):
        fake_supabase.set_table(
            "users", FakeSupabaseQuery(data=[_user_row(role="admin")])
        )
        fake_supabase.set_table(
            "tenders",
            FakeSupabaseQuery(data=[_full_tender_row(authenticity_status="suspicious")]),
        )
        resp = client.get("/api/v1/tenders/tender-9", headers=auth_headers)
        assert resp.status_code == 200

    def test_detail_free_tier_is_gated(self, client, auth_headers, fake_supabase):
        fake_supabase.set_table("users", FakeSupabaseQuery(data=[_user_row()]))
        fake_supabase.set_table(
            "tenders", FakeSupabaseQuery(data=[_full_tender_row()])
        )
        resp = client.get("/api/v1/tenders/tender-9", headers=auth_headers)
        assert resp.status_code == 200
        body = resp.json()
        assert body["tier_gated"] is True
        assert body["contact_email"] is None
        assert body["document_urls"] is None
        assert body["eligibility_criteria"] is None

    def test_detail_paid_tier_sees_contacts(self, client, auth_headers, fake_supabase):
        """Regression: subscription_tier was read off the get_current_user dict,
        which never contains it — paying users were permanently tier-gated."""
        fake_supabase.set_table(
            "users", FakeSupabaseQuery(data=[_user_row(subscription_tier="pro")])
        )
        fake_supabase.set_table(
            "tenders", FakeSupabaseQuery(data=[_full_tender_row()])
        )
        resp = client.get("/api/v1/tenders/tender-9", headers=auth_headers)
        assert resp.status_code == 200
        body = resp.json()
        assert body["tier_gated"] is False
        assert body["contact_email"] == "procurement@rea.org.zm"
        assert body["document_urls"] == [
            {"name": "Bidding Document", "url": "https://x/1.pdf"}
        ]

    def test_detail_expired_subscription_is_gated(
        self, client, auth_headers, fake_supabase
    ):
        fake_supabase.set_table(
            "users",
            FakeSupabaseQuery(
                data=[
                    _user_row(
                        subscription_tier="pro",
                        subscription_expires_at="2020-01-01T00:00:00Z",
                    )
                ]
            ),
        )
        fake_supabase.set_table(
            "tenders", FakeSupabaseQuery(data=[_full_tender_row()])
        )
        resp = client.get("/api/v1/tenders/tender-9", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["tier_gated"] is True


class TestTenderList:
    def test_list_smoke_with_filters(self, client, fake_supabase):
        """The added authenticity exclusion must not break the query chain."""
        fake_supabase.set_table(
            "tenders",
            FakeSupabaseQuery(
                data=[
                    {
                        "id": "tender-1",
                        "title": "Supply of office furniture",
                        "procuring_entity": "Ministry of Health",
                        "procuring_entity_verified": True,
                        "category": "Goods",
                        "sector": "Health",
                        "tender_type": "Open",
                        "funding_source": "GRZ",
                        "reference_number": "MOH/2026/01",
                        "province": "Lusaka",
                        "closing_date": "2026-08-01T00:00:00Z",
                        "opening_date": None,
                        "pre_bid_meeting_at": None,
                        "estimated_value_min_ngwee": None,
                        "estimated_value_max_ngwee": None,
                        "bid_security_amount_ngwee": None,
                        "bid_security_currency": "ZMW",
                        "document_fee_ngwee": None,
                        "authenticity_status": "verified",
                        "is_active": True,
                        "created_at": "2026-07-01T00:00:00Z",
                    }
                ],
                count=1,
            ),
        )
        resp = client.get("/api/v1/tenders?sector=Health&q=furniture")
        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 1
        assert body["items"][0]["id"] == "tender-1"


class TestTenderSitemap:
    def test_list_tenders_for_sitemap(self, client, fake_supabase):
        fake_supabase.set_table(
            "tenders",
            FakeSupabaseQuery(
                data=[
                    {
                        "id": "tender-123",
                        "updated_at": "2026-06-01T12:00:00Z",
                        "created_at": "2026-05-01T12:00:00Z",
                    }
                ]
            ),
        )
        resp = client.get("/api/v1/tenders/sitemap")
        assert resp.status_code == 200
        body = resp.json()
        assert body["ids"][0]["id"] == "tender-123"
        assert body["ids"][0]["lastmod"] == "2026-06-01T12:00:00Z"

