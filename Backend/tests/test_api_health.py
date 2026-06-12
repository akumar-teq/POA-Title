def test_health_ok(client):
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_missing_api_key(client):
    res = client.get("/api/v1/admin/stats")
    assert res.status_code == 401


def test_invalid_api_key(client):
    res = client.get("/api/v1/admin/stats", headers={"x-api-key": "bad-key"})
    assert res.status_code == 401


def test_valid_api_key(client, auth_headers):
    res = client.get("/api/v1/admin/stats", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()
    assert data["success"] is True
    assert "total" in data["data"]
