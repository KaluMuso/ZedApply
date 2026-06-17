import pytest
from tests.conftest import FakeSupabaseQuery

def test_jobs_list_company_slug(client, fake_supabase):
    """
    Test that the /jobs endpoint correctly maps the nested 'companies(slug)' 
    into 'company_slug' on the response model.
    """
    fake_supabase.set_table(
        "jobs_user_facing",
        FakeSupabaseQuery(
            data=[
                {
                    "id": "job-with-id",
                    "title": "Software Eng",
                    "company": "Kalu Inc",
                    "company_id": "comp-uuid",
                    "companies": {"slug": "kalu-inc"},
                    "description": "Desc",
                    "posted_at": "2026-06-10T00:00:00Z",
                    "source": "manual",
                    "is_review_required": False,
                    "visibility_status": "open",
                    "is_active": True,
                },
                {
                    "id": "job-no-id",
                    "title": "Data Eng",
                    "company": "No ID Corp",
                    "company_id": None,
                    "companies": None,
                    "description": "Desc 2",
                    "posted_at": "2026-06-11T00:00:00Z",
                    "source": "manual",
                    "is_review_required": False,
                    "visibility_status": "open",
                    "is_active": True,
                }
            ],
            count=2,
        ),
    )
    
    # Mock job_skills since the endpoint fetches them in a follow-up query
    fake_supabase.set_table(
        "job_skills",
        FakeSupabaseQuery(data=[])
    )

    resp = client.get("/api/v1/jobs")
    assert resp.status_code == 200
    data = resp.json()
    jobs = data["jobs"]
    
    assert len(jobs) == 2
    
    job1 = next(j for j in jobs if j["id"] == "job-with-id")
    assert job1["company_slug"] == "kalu-inc"
    
    job2 = next(j for j in jobs if j["id"] == "job-no-id")
    assert job2["company_slug"] is None
