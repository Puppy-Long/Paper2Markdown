from pathlib import Path

from fastapi.testclient import TestClient

from paper2markdown.api.app import create_app
from paper2markdown.config import Settings


def test_health_and_upload_validation(tmp_path: Path) -> None:
    app = create_app(Settings(runtime_dir=tmp_path / "runtime"))
    with TestClient(app) as client:
        assert client.get("/api/health").json()["version"] == "0.2.0"
        response = client.post(
            "/api/runs",
            files={"file": ("notes.txt", b"not pdf", "text/plain")},
            data={"mineru_token": "token", "deepseek_api_key": "key"},
        )
        assert response.status_code == 400
