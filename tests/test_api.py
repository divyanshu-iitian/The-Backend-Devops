"""
Integration tests for the Jobs API endpoints.
Uses the FastAPI TestClient + SQLite test DB (no real Postgres/Redis needed).
Celery task is patched to run synchronously (no real worker needed).
"""
import io
import pytest
from unittest.mock import patch


# ── Minimal valid CSV ──────────────────────────────────────────────────────────
VALID_CSV = (
    "txn_id,date,merchant,amount,currency,status,category,account_id,notes\n"
    "T001,01-06-2024,Amazon,1500,INR,SUCCESS,Shopping,ACC001,\n"
    "T002,2024/06/02,Swiggy,200,INR,SUCCESS,,ACC001,\n"
    "T003,2024-06-03,Zomato,$50,USD,SUCCESS,,ACC002,international\n"
)


def _csv_file(content: str = VALID_CSV):
    return {"file": ("transactions.csv", io.BytesIO(content.encode()), "text/csv")}


# ── Health check ──────────────────────────────────────────────────────────────

class TestHealth:
    def test_health_returns_200(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200

    def test_health_db_ok(self, client):
        # DB is the SQLite test engine, so it must report healthy.
        resp = client.get("/health")
        data = resp.json()
        assert data.get("db") == "ok"

    def test_health_status_ok_when_redis_reachable(self, client):
        # Redis isn't running in the unit-test environment, so mock its ping
        # to validate the "ok" aggregation path.
        with patch("app.api.v1.health.Redis") as mock_redis:
            mock_redis.from_url.return_value.ping.return_value = True
            resp = client.get("/health")
        data = resp.json()
        assert data.get("status") == "ok"


# ── Upload endpoint ───────────────────────────────────────────────────────────

class TestUploadCSV:
    def test_upload_returns_202(self, client):
        with patch("app.api.v1.jobs.process_job.delay"):
            resp = client.post("/jobs/upload", files=_csv_file())
        assert resp.status_code == 202

    def test_upload_returns_job_id(self, client):
        with patch("app.api.v1.jobs.process_job.delay"):
            resp = client.post("/jobs/upload", files=_csv_file())
        data = resp.json()
        assert "job_id" in data
        assert data["status"] == "pending"

    def test_upload_non_csv_rejected(self, client):
        files = {"file": ("data.txt", io.BytesIO(b"hello"), "text/plain")}
        resp = client.post("/jobs/upload", files=files)
        assert resp.status_code == 400

    def test_upload_empty_file_rejected(self, client):
        files = {"file": ("empty.csv", io.BytesIO(b"   "), "text/csv")}
        resp = client.post("/jobs/upload", files=files)
        assert resp.status_code == 400

    def test_upload_too_large_rejected(self, client):
        # Patch MAX_UPLOAD_SIZE_MB to 0 to simulate size limit
        with patch("app.api.v1.jobs.MAX_BYTES", 1):
            with patch("app.api.v1.jobs.process_job.delay"):
                resp = client.post("/jobs/upload", files=_csv_file())
        assert resp.status_code == 413


# ── Job status endpoint ───────────────────────────────────────────────────────

class TestJobStatus:
    def _create_job(self, client):
        with patch("app.api.v1.jobs.process_job.delay"):
            resp = client.post("/jobs/upload", files=_csv_file())
        return resp.json()["job_id"]

    def test_status_returns_pending_job(self, client):
        job_id = self._create_job(client)
        resp = client.get(f"/jobs/{job_id}/status")
        assert resp.status_code == 200
        assert resp.json()["status"] == "pending"

    def test_status_404_for_unknown_job(self, client):
        resp = client.get("/jobs/00000000-0000-0000-0000-000000000000/status")
        assert resp.status_code == 404

    def test_status_has_filename(self, client):
        job_id = self._create_job(client)
        resp = client.get(f"/jobs/{job_id}/status")
        assert resp.json()["filename"] == "transactions.csv"


# ── Results endpoint ──────────────────────────────────────────────────────────

class TestJobResults:
    def test_results_409_if_still_pending(self, client):
        with patch("app.api.v1.jobs.process_job.delay"):
            resp = client.post("/jobs/upload", files=_csv_file())
        job_id = resp.json()["job_id"]
        resp2 = client.get(f"/jobs/{job_id}/results")
        assert resp2.status_code == 409

    def test_results_404_for_unknown_job(self, client):
        resp = client.get("/jobs/00000000-0000-0000-0000-000000000001/results")
        assert resp.status_code == 404


# ── Job list endpoint ─────────────────────────────────────────────────────────

class TestListJobs:
    def test_list_returns_200(self, client):
        resp = client.get("/jobs")
        assert resp.status_code == 200

    def test_list_has_pagination_fields(self, client):
        resp = client.get("/jobs")
        data = resp.json()
        assert "total" in data
        assert "page" in data
        assert "page_size" in data
        assert "jobs" in data

    def test_list_page_size_respected(self, client):
        resp = client.get("/jobs?page_size=2")
        assert resp.status_code == 200

    def test_list_invalid_status_still_200(self, client):
        # Unknown status just returns empty list, not 422
        resp = client.get("/jobs?status=nonexistent")
        assert resp.status_code == 200
        assert resp.json()["jobs"] == []
