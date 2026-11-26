import os
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

# В тестах используется отдельная временная база, не основная БД пользователя.
_tempdir = tempfile.TemporaryDirectory()
os.environ["DATABASE_PATH"] = str(Path(_tempdir.name) / "test.db")
from backend.main import app  # noqa: E402


def test_crud_endpoints():
    with TestClient(app) as client:
        doctors = client.get("/api/doctors")
        assert doctors.status_code == 200
        assert len(doctors.json()) >= 8
        doctor_id = doctors.json()[0]["id"]
        assert client.get(f"/api/doctors/{doctor_id}").status_code == 200
        assert client.get("/api/doctors/missing").status_code == 404
        rows = client.get("/api/appointments")
        assert len(rows.json()) >= 8
        payload = {"patient_name": "Новый пациент", "doctor_id": doctor_id,
                   "appointment_date": "2028-04-01", "appointment_time": "14:00", "phone": "+77001234567"}
        response = client.post("/api/appointments", json=payload)
        assert response.status_code == 201, response.text
        created_id = response.json()["id"]
        assert client.get(f"/api/appointments/{created_id}").status_code == 200
        assert client.post("/api/appointments", json=payload).status_code == 409
        changed = {**payload, "appointment_time": "16:30"}
        assert client.put(f"/api/appointments/{created_id}", json=changed).status_code == 200
        assert client.delete(f"/api/appointments/{created_id}").status_code == 204
        assert client.get(f"/api/appointments/{created_id}").status_code == 404
        assert client.post("/api/appointments", json={}).status_code == 422
        assert client.get("/").status_code == 200
        assert client.get("/js/app.js").status_code == 200
        assert client.get("/api/health").json()["status"] == "ok"
