"""Route /health : convention du registre homeOS (portal/README.md)."""
from __future__ import annotations

from assistant_emploi.app import server
from assistant_emploi.config import APP_VERSION


def test_health_ok():
    response = server.test_client().get("/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok", "version": APP_VERSION}


def test_health_degraded_when_db_unreadable(monkeypatch):
    import assistant_emploi.app as app_module

    class BrokenEngine:
        def connect(self):
            raise OSError("disque absent")

    monkeypatch.setattr(app_module, "engine", BrokenEngine())
    response = server.test_client().get("/health")
    assert response.status_code == 200
    body = response.get_json()
    assert body["status"] == "degraded"
    assert "disque absent" in body["detail"]


def test_version_read_from_file():
    assert APP_VERSION not in ("", "dev")
