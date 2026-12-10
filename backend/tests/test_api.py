import os
import tempfile

os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["LLM_MODE"] = "rules"
os.environ["SIM_AUTOSTART"] = "false"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


def test_report_and_fetch_incident(tmp_path):
    with TestClient(app) as client:
        r = client.post("/api/incidents", json={"district": "MGK", "hazard": "landslide", "level": "Red",
                                                "note": "Slip near Madikeri"})
        assert r.status_code == 201
        inc = r.json()
        assert inc["status"] == "dispatched"
        assert inc["plan"]["rescue_units"][0]["id"].startswith("FRS-")
        assert client.get(f"/api/incidents/{inc['id']}").json()["id"] == inc["id"]


def test_rejects_unknown_district():
    with TestClient(app) as client:
        r = client.post("/api/incidents", json={"district": "XXX", "hazard": "flood", "level": "Red"})
        assert r.status_code == 422


def test_sensor_reading_below_warning_creates_no_incident():
    with TestClient(app) as client:
        r = client.post("/api/readings", json={"sensor_id": "RG-MYR", "value": 1.0})
        assert r.status_code == 201
        assert r.json()["incident"] is None


def test_closing_road_changes_routes():
    with TestClient(app) as client:
        r = client.post("/api/roads/BLR-MYS", json={"closed": True})
        assert r.json()["blocked"] is True
        client.post("/api/roads/BLR-MYS", json={"closed": False})


def test_websocket_sends_snapshot_first():
    with TestClient(app) as client:
        with client.websocket_connect("/ws/live") as ws:
            msg = ws.receive_json()
            assert msg["type"] == "snapshot"
            assert len(msg["world"]["districts"]) == 12
