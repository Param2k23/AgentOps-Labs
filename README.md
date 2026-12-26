# AgentOps-Labs • Enterprise Agent Lab

Build a simulated enterprise World, upload policies, write tasks and compare model answers against a rubric. The runtime executes a bounded retrieval and evaluation workflow. The current product supports prompt and model experiments. Autonomous tool selection and durable job delivery remain future work.

```mermaid
flowchart LR
 UI[Next.js / React / TypeScript] --> API[FastAPI]
 API --> SQL[SQLAlchemy / Alembic]
 API --> Ingest[Extract and chunk]
 Ingest --> MiniLM[Sentence Transformers]
 MiniLM --> SQL
 API --> Graph[LangGraph per run]
 Graph --> Search[World and document scoped search]
 Search --> Cache[Optional Redis query vectors]
 Search --> PG[PostgreSQL pgvector or SQLite NumPy]
 SQL --> PG
 Graph --> LLM[LiteLLM generator and judge]
 Graph --> SQL
```

## Interview quick start

Follow the [demo guide](docs/interview-demo-guide.md) for Docker or SQLite and the [repository map](docs/repository-structure.md) for code navigation. The demo creates two synthetic policies and four traced evaluations. MiniLM runs locally. Generation, judge scores and token counts are scripted. Normal application execution still uses providers.

## Run locally

Use Python 3.12, Poetry 2 and Node 20. Start in the repository root. The default database is SQLite under backend. Back up existing databases and uploads before upgrades.

```sh
cd backend
poetry env use 3.12
poetry install --no-root
poetry run alembic upgrade head
poetry run python demo.py
poetry run uvicorn main:app
```

In another terminal from the root run

```sh
cd frontend
npm ci
npm run build
npm run start
```

Open [the app](http://localhost:3000) or [interactive API docs](http://localhost:8000/docs). First embedding use needs the all-MiniLM-L6-v2 weights. To populate the local cache before offline tests run from backend

```sh
poetry run python -c "from services.embedding import EmbeddingService; print(len(EmbeddingService().generate_embedding('leave policy')))"
```

## Configuration

Use process variables or an ignored backend/.env for native execution. Compose reads its root environment. Set browser variables before building Next.js.

| Variable | Purpose |
|---|---|
| DATABASE_URL | Async SQLAlchemy DSN using sqlite+aiosqlite, postgresql+psycopg or postgresql+asyncpg |
| REDIS_URL, CACHE_TTL | Optional Redis cache, 900 seconds by default |
| LLM_PROVIDER | gemini by default or openrouter. Also selects the judge |
| GEMINI_API_KEY, OPENROUTER_API_KEY | Supply privately for the providers in use |
| GEMINI_MODEL, LLM_TIMEOUT, LLM_TEMPERATURE | gemini-2.5-flash, 30 seconds per request, 0 |
| UPLOAD_DIR, MAX_UPLOAD_BYTES | storage/uploads and 10485760 by default |
| CORS_ORIGINS | JSON array of allowed browser origins |
| NEXT_PUBLIC_API_BASE_URL | Defaults to http://localhost:8000/api/v1 |
| BENCHMARK_API_URL | Benchmark client base URL including /api/v1 |

## Docker and migrations

For fresh infrastructure use a distinct Compose project. Wait for pg_isready to succeed before migration. The API container does not automatically modify a database.

```sh
docker compose -p agentlabdev up -d --wait postgres redis
docker compose -p agentlabdev build
docker compose -p agentlabdev run --rm backend alembic upgrade head
docker compose -p agentlabdev up -d --wait
docker compose -p agentlabdev exec backend python demo.py
```

PostgreSQL 16 needs the vector extension available and permission to enable it. For existing Alpine clusters, test a backup restore into a fresh compatible pgvector cluster before switching images. Keep original volumes. The repaired 6c61bde8544f creates missing experiment objects on fresh upgrades. If a database was stamped past this revision with missing tables, reconcile it on a restored copy first. See [migration and recovery notes](docs/engineering-walkthrough.md).

Compose publishes ports on loopback. Use `docker compose -p agentlabdev stop` after runs finish. Reuse the same project for the database, uploads and Hugging Face cache. Each optional demo invocation adds another tagged World. Use a separate demo database to keep synthetic scores out of real comparisons.

## API walkthrough

Use the returned UUIDs in subsequent requests. The multipart example expects a local policy.txt. Model execution and the benchmark CLI can incur charges. The test suite exercises both generation and judging offline.

```sh
curl -X POST http://localhost:8000/api/v1/worlds -H 'Content-Type: application/json' -d '{"name":"HR"}'
curl -F 'file=@policy.txt;type=text/plain' http://localhost:8000/api/v1/documents/worlds/WORLD_ID/upload
curl -X POST http://localhost:8000/api/v1/tasks -H 'Content-Type: application/json' -d '{"world_id":"WORLD_ID","document_id":"DOCUMENT_ID","title":"How much leave?","ground_truth":"14 days"}'
curl http://localhost:8000/api/v1/tasks/TASK_ID/retrieval
```

For an optional live check configure the required key privately. Use a synthetic document, inspect GET /api/v1/models and submit one experiment. Poll the comparison until every run is terminal. The default template comes from Alembic. Supply a prompt_template_id to compare variants in separate experiments.

```sh
curl -X POST http://localhost:8000/api/v1/experiments -H 'Content-Type: application/json' -d '{"name":"Leave","task_id":"TASK_ID","models":["gemini-2.5-flash"]}'
curl http://localhost:8000/api/v1/experiments/EXPERIMENT_ID/compare
curl http://localhost:8000/api/v1/evaluation-runs/RUN_ID
```

The run includes stage events and nullable USD cost. The response, feedback and trace live in the database. Token and latency totals combine successful generation and judging calls including a successful formatting repair. Provider latency excludes retrieval. Full benchmark runs use `poetry run python -m benchmark.run_benchmark` and write to backend/benchmark_results under a fresh ID. Historical artifacts under backend/benchmark are unverified.

## Verification

From backend run `poetry run pytest -q -rs`, `poetry run ruff check .` and `poetry run mypy .`. Tests isolate SQLite, uploads and model calls. Two embedding tests need cached weights. Set TEST_POSTGRES_URL only for a separate migrated test database and TEST_REDIS_URL for a disposable Redis instance. Run `poetry run pytest tests/test_storage.py -q -rs`. PostgreSQL fixtures roll back and Redis keys expire. From frontend run `npm run typecheck`, `npm run lint` and `npm run build` sequentially.

Read the [audit](docs/implementation-audit.md), [engineering walkthrough](docs/engineering-walkthrough.md) and [capability matrix](docs/application-capability-matrix.md). Future priorities include crash-safe delivery, measured vector indexing, browser automation and resolving remaining static analysis findings.

MIT license.
