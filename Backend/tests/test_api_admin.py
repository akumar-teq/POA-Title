def test_stats_shape(client, auth_headers):
    res = client.get("/api/v1/admin/stats", headers=auth_headers)
    assert res.status_code == 200
    d = res.json()["data"]
    for key in ("total", "completed", "failed", "active", "by_status"):
        assert key in d


def test_jobs_list(client, auth_headers):
    res = client.get("/api/v1/admin/jobs", headers=auth_headers)
    assert res.status_code == 200
    d = res.json()["data"]
    assert "jobs" in d
    assert "pagination" in d
    p = d["pagination"]
    assert p["page"] == 1
    assert p["per_page"] == 25


def test_jobs_pagination(client, auth_headers):
    res = client.get("/api/v1/admin/jobs?page=1&per_page=5", headers=auth_headers)
    assert res.status_code == 200
    assert res.json()["data"]["pagination"]["per_page"] == 5


def test_jobs_filter_invalid_status(client, auth_headers):
    res = client.get("/api/v1/admin/jobs?status=NONSENSE", headers=auth_headers)
    assert res.status_code == 400


def test_jobs_filter_valid_status(client, auth_headers):
    res = client.get("/api/v1/admin/jobs?status=COMPLETED", headers=auth_headers)
    assert res.status_code == 200


def test_job_not_found(client, auth_headers):
    res = client.get("/api/v1/admin/jobs/nonexistent-id", headers=auth_headers)
    assert res.status_code == 404


def test_nfc_not_found(client, auth_headers):
    res = client.get("/api/v1/admin/jobs/nonexistent-id/nfc", headers=auth_headers)
    assert res.status_code == 404
