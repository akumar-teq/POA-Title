def test_tenant_info(client, auth_headers):
    res = client.get("/api/v1/cms/tenant", headers=auth_headers)
    assert res.status_code == 200
    d = res.json()["data"]
    assert "tenant" in d
    assert d["tenant"]["firm_id"] == "FIRM-001"


def test_billing_shape(client, auth_headers):
    res = client.get("/api/v1/cms/billing", headers=auth_headers)
    assert res.status_code == 200
    d = res.json()["data"]
    assert "records" in d
    assert "summary" in d
    assert "monthly_breakdown" in d
    assert "pagination" in d


def test_audit_logs_shape(client, auth_headers):
    res = client.get("/api/v1/cms/audit-logs", headers=auth_headers)
    assert res.status_code == 200
    d = res.json()["data"]
    assert "logs" in d
    assert "pagination" in d


def test_pipeline_health_shape(client, auth_headers):
    res = client.get("/api/v1/cms/pipeline-health", headers=auth_headers)
    assert res.status_code == 200
    d = res.json()["data"]
    for key in ("total_jobs", "jobs_last_7_days", "error_rate_pct", "by_status"):
        assert key in d
