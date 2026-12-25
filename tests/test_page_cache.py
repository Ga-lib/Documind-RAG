"""After an update, visitors must not keep running an old script."""
from fastapi.testclient import TestClient

from app.main import app


def test_page_and_script_are_checked_on_every_visit():
    client = TestClient(app)
    for path in ("/", "/static/script.js"):
        response = client.get(path)
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-cache"
    assert "cache-control" not in client.get("/health").headers
