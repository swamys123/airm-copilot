from fastapi.testclient import TestClient

from airm.api.main import create_app
from airm.core.config import Settings


def test_health_endpoint_returns_ok() -> None:
    client = TestClient(create_app(Settings()))

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
