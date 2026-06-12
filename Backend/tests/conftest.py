"""
Shared pytest fixtures.
Uses the real DB configured in .env — run against a test DB or the dev DB.
"""
import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app.core.database import SyncSessionLocal
from app.models.tenant import Tenant

TEST_API_KEY = "test-api-key-12345"


@pytest.fixture(scope="session")
def app():
    return create_app()


@pytest.fixture(scope="session")
def client(app):
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


@pytest.fixture(scope="session")
def auth_headers():
    return {"x-api-key": TEST_API_KEY}


@pytest.fixture(scope="session")
def tenant_id():
    with SyncSessionLocal() as session:
        t = session.query(Tenant).filter_by(api_key=TEST_API_KEY).first()
        assert t is not None, f"No tenant with api_key={TEST_API_KEY} — run create_tables.py first"
        return t.id
