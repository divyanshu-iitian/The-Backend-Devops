# AI-Powered Transaction Processing Pipeline

Backend pipeline that accepts a CSV of raw financial transactions, cleans and validates the data, runs anomaly detection, classifies uncategorised transactions via Gemini Flash, and produces a structured JSON summary.

## Submission

| Deliverable | Link |
|-------------|------|
| GitHub repository | https://github.com/divyanshu-iitian/The-Backend-Devops |
| Architecture diagram (draw.io) | [`architecture.drawio`](architecture.drawio) — open at [app.diagrams.net](https://app.diagrams.net) |
| 3-minute technical video | https://drive.google.com/file/d/1GgPUCZDPp8RulyIXb1O6kZ-ZSDHJpkxn/view?usp=sharing |

## Stack

| Layer | Tech |
|-------|------|
| API | FastAPI + Uvicorn |
| Task queue | Celery + Redis |
| Database | PostgreSQL + SQLAlchemy + Alembic |
| AI | Google Gemini 1.5 Flash |
| Containers | Docker Compose |

## Quick Start

```bash
git clone <repo-url>
cd alemeno-ai-transaction-pipeline

docker compose up --build
```

That's it — no manual setup. The stack boots with sensible defaults and runs in
**mock LLM mode** (deterministic classification, no API key required), so every
endpoint works end-to-end out of the box.

### Enabling real Gemini calls (optional)

Provide a Gemini API key and the worker switches to live LLM classification and
narrative generation. Either export it before starting:

```bash
# Linux/macOS
export GEMINI_API_KEY=your_key
export MOCK_GEMINI=false
docker compose up --build
```

or copy the example env file and edit it:

```bash
cp .env.example .env   # set GEMINI_API_KEY and MOCK_GEMINI=false
docker compose up --build
```

The API is ready at http://localhost:8000 once all four containers are healthy.

## API Endpoints

### Upload CSV
```bash
curl -X POST http://localhost:8000/jobs/upload \
  -F "file=@transactions.csv"
```
Returns a `job_id`. Processing begins immediately in the background.

### Poll job status
```bash
curl http://localhost:8000/jobs/{job_id}/status
```
Status transitions: `pending → processing → completed | failed`

When `completed`, the response includes a `summary` field with spend totals, top merchants, anomaly count, and a 2-3 sentence LLM narrative.

### Get full results
```bash
curl http://localhost:8000/jobs/{job_id}/results
```
Returns:
- `transactions` — all cleaned records
- `anomalies` — flagged subset
- `spend_by_category` — per-category spend breakdown
- `summary` — LLM narrative JSON

### List all jobs
```bash
# All jobs (paginated)
curl "http://localhost:8000/jobs?page=1&page_size=20"

# Filter by status
curl "http://localhost:8000/jobs?status=completed"
```

### Health check
```bash
curl http://localhost:8000/health
```

## Processing Pipeline

Each job runs these steps in order inside the Celery worker:

1. **Data Cleaning** — normalize date formats (DD-MM-YYYY + YYYY/MM/DD → ISO 8601), strip `$` from amounts, uppercase currency and status, fill missing categories with `Uncategorised`, remove exact duplicate rows.

2. **Anomaly Detection** — flag transactions where amount exceeds 3× the account's median. Also flag USD transactions from domestic-only merchants (Swiggy, Zomato, Ola, IRCTC, Jio Recharge, BookMyShow, HDFC ATM).

3. **LLM Classification** — collect all `Uncategorised` rows, batch into groups of 20, make one Gemini call per batch. If a batch fails all 3 retry attempts, rows are marked `llm_failed=true` and processing continues.

4. **LLM Narrative Summary** — single final Gemini call returning validated JSON: total spend by currency, top 3 merchants, anomaly count, narrative, risk level.

5. **Persist** — write all transactions to PostgreSQL; store summary in `job_summaries` table.

## Environment Variables

| Variable | Default | Notes |
|----------|---------|-------|
| `DATABASE_URL` | — | Required |
| `REDIS_URL` | — | Required |
| `GEMINI_API_KEY` | — | Required unless `MOCK_GEMINI=true` |
| `MOCK_GEMINI` | `true` (in Docker) | Returns deterministic mock data, no API calls. Set `false` + provide a key for live Gemini. |
| `LLM_BATCH_SIZE` | `20` | Rows per Gemini classification call |
| `MAX_UPLOAD_SIZE_MB` | `50` | Max CSV upload size |

## Schema

Three tables: `jobs`, `transactions`, `job_summaries`.

Transactions use typed columns (`DATE`, `NUMERIC`, `VARCHAR`) for all fields. `raw_payload JSONB` stores the original pre-clean row for debugging.

## Interactive Docs

Swagger UI: http://localhost:8000/docs

## Testing

Unit and integration tests are in the `tests/` directory. They use SQLite in-memory so **no Postgres or Redis is needed**.

```bash
# Install deps (if running outside Docker)
pip install -r requirements.txt

# Run all tests
pytest

# Run with coverage
pytest --tb=short -v
```

Tests cover (**56 passing**):
- **`test_cleaner.py`** — date normalization, amount parsing, deduplication, field normalization
- **`test_anomaly.py`** — 3× median rule, USD + domestic-only merchant rule (all 7 merchants)
- **`test_gemini.py`** — mock mode classification, API failure fallback, narrative validation
- **`test_api.py`** — all HTTP endpoints (upload, status, results, list) via FastAPI TestClient

## Requirements Coverage

Every requirement from the assignment brief, mapped to where it lives:

| Requirement | Where |
|-------------|-------|
| `POST /jobs/upload` — validate, create `pending` Job, enqueue, return `job_id` | [`app/api/v1/jobs.py`](app/api/v1/jobs.py) |
| `GET /jobs/{id}/status` — status + summary when completed | [`app/api/v1/jobs.py`](app/api/v1/jobs.py) |
| `GET /jobs/{id}/results` — transactions, anomalies, per-category spend, narrative | [`app/api/v1/jobs.py`](app/api/v1/jobs.py) |
| `GET /jobs` + `?status=` filter | [`app/api/v1/jobs.py`](app/api/v1/jobs.py) |
| Cleaning: ISO dates, strip `$`, uppercase status, fill `Uncategorised`, dedup | [`app/services/cleaner.py`](app/services/cleaner.py) |
| Anomaly: 3× account median + USD on domestic-only merchant | [`app/services/anomaly.py`](app/services/anomaly.py) |
| LLM classification — **batched**, uncategorised rows only | [`app/services/gemini.py`](app/services/gemini.py) |
| LLM narrative — **single call**, JSON, `risk_level` | [`app/services/gemini.py`](app/services/gemini.py) |
| Retry 3× exponential backoff → `llm_failed`, job continues | [`app/services/gemini.py`](app/services/gemini.py) |
| Data model (Job / Transaction / JobSummary) | [`app/models/`](app/models/) |
| Single `docker compose up`, zero manual setup | [`docker-compose.yml`](docker-compose.yml) |
| Async pipeline orchestration (5 ordered steps) | [`app/tasks/process_job.py`](app/tasks/process_job.py) |
