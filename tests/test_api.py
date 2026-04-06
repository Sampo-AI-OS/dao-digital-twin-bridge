from fastapi.testclient import TestClient

from main import app


def _login(client: TestClient) -> str:
    response = client.post("/api/v1/auth/token", data={"username": "admin", "password": "changeme"})
    assert response.status_code == 200
    return response.json()["access_token"]


def test_health_endpoint() -> None:
    with TestClient(app) as client:
        response = client.get("/health")
        assert response.status_code == 200
        payload = response.json()
        assert payload["status"] == "ok"
        assert payload["total_twins"] >= 4


def test_dashboard_and_twin_flow() -> None:
    with TestClient(app) as client:
        token = _login(client)
        headers = {"Authorization": f"Bearer {token}"}

        dashboard = client.get("/api/v1/dashboard", headers=headers)
        assert dashboard.status_code == 200
        assert dashboard.json()["total_twins"] >= 4

        create_twin = client.post(
            "/api/v1/twins",
            json={
                "name": "Pump Station PS-12",
                "asset_type": "Pump",
                "location": "Harbor Zone A",
                "metadata": {"criticality": "medium"},
            },
            headers=headers,
        )
        assert create_twin.status_code == 200
        twin_id = create_twin.json()["id"]

        ingest = client.post(
            "/api/v1/telemetry/ingest",
            json={
                "twin_id": twin_id,
                "source_platform": "opcua_gateway",
                "readings": [
                    {"property_name": "temperature", "value": 58.2, "unit": "C"},
                    {"property_name": "power", "value": 1220.0, "unit": "W"},
                ],
            },
            headers=headers,
        )
        assert ingest.status_code == 200
        assert ingest.json()["ingested_count"] == 2

        twin = client.get(f"/api/v1/twins/{twin_id}", headers=headers)
        assert twin.status_code == 200
        assert twin.json()["current_state"]["temperature"] == 58.2
