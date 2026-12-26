# Interview demo

Use synthetic data on a private laptop. Start in the repository root with free ports 3000 and 8000 and no inherited provider keys, external tracing or database overrides. Choose **one** setup. Keep provider keys empty throughout. First installation requires network access and disk space for packages and MiniLM. Rehearse before presenting.

## Docker Desktop with Linux containers

Use a new project name for a fresh database. Reuse that name to keep your records. Ports 5432 and 6379 must also be available.

```sh
docker compose -p labdemo config --quiet
docker compose -p labdemo up -d --wait postgres redis
docker compose -p labdemo build
docker compose -p labdemo run --rm backend alembic upgrade head
docker compose -p labdemo up -d --wait
docker compose -p labdemo exec backend python demo.py
docker compose -p labdemo ps
```

The loader uses the same database, uploads and encoder cache as the API. It prints comparison, retrieval and run paths. Keep these for the demo. The API health response alone does not prove migration or model readiness.

## Native SQLite without Docker

Use Python 3.12, Poetry 2 and Node 20 or 22. In PowerShell, use `npm.cmd` if script execution is restricted. Start from a clean backend environment without a local .env overriding defaults.

On a fresh Windows machine without Poetry, install the tool separately from the backend environment. From the repository root run the following in PowerShell. On later launches repeat just the PATH assignment if needed.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install poetry==2.4.1
$env:Path = "$PWD\.venv\Scripts;$env:Path"
```

```sh
cd backend
poetry env use 3.12
poetry install --no-root
poetry run alembic upgrade head
poetry run python demo.py
poetry run uvicorn main:app --host 127.0.0.1 --port 8000
```

SQLite defaults to backend/agentlab.db. To isolate an existing installation, set `$env:DATABASE_URL="sqlite+aiosqlite:///interview.db"` before migration in PowerShell or `export DATABASE_URL=sqlite+aiosqlite:///interview.db` in Bash. Repeat this setting for all backend terminals. Redis is optional.

In a second terminal from the root run

```sh
cd frontend
npm ci
npm run build
npm run start
```

Reuse the build until code or public configuration changes. For offline rehearsal after caching MiniLM set `HF_HUB_OFFLINE=1` in the backend environment before startup. No development watcher is required.

## Two to three minutes

1. **0:00–0:35** Open [Worlds](http://localhost:3000/worlds). Find the Synthetic tag and Northwind Operations. Show Leave.txt and Support.txt under [Documents](http://localhost:3000/documents).
2. **0:35–1:10** Open [Tasks](http://localhost:3000/tasks). Use Test Retrieval on the leave question. Show the 14-day policy and similarity. The priority incident policy says 15 minutes. Each short document produces one real MiniLM chunk. This demonstrates scope and retrieval, with multi-candidate ranking tested separately.
3. **1:10–1:55** Show [templates](http://localhost:3000/prompt-templates) and [Experiments](http://localhost:3000/experiments). Open View Comparison for a Synthetic experiment. Two model configurations produce scripted answers and judge scores of 95 and 85. Token counts are synthetic. These comparisons establish wiring only. Never cite them as measured model quality, prices or provider speed.
4. **1:55–2:35** Open a printed evaluation path on http://localhost:8000 and inspect trace, response and feedback. Follow load, context, retrieve, template selection, build, generate and judge. Show [API docs](http://localhost:8000/docs) and [health](http://localhost:8000/health).

**Run again** with the same demo.py command. Each invocation creates a new tagged World, two tasks, two templates, two experiments and four runs. The loader calls FastAPI in process and waits for background work. Only that process mocks generation and judging. Normal UI execution uses configured providers and can incur charges. Avoid live execution for this rehearsal.

## Recovery and shutdown

- If startup fails inspect `docker compose -p labdemo logs --tail 60` and `docker compose -p labdemo ps`. Start Docker Desktop and check ports. Set POSTGRES_PORT or REDIS_PORT for host conflicts. For changed API or UI ports also match NEXT_PUBLIC_API_BASE_URL and CORS_ORIGINS and rebuild frontend. Custom PostgreSQL credentials require a matching DATABASE_URL using the internal hostname postgres and port 5432.
- For missing tables check the target database, back up existing data and run the matching migration command. Use asyncpg for native Windows PostgreSQL if psycopg reports ProactorEventLoop. Use the supplied pgvector image for a fresh cluster.
- For interrupted downloads retry the build or Poetry install. Check connectivity to Hugging Face on first upload. For indexing errors use the saved document ID with POST /api/v1/documents/{id}/chunks/rebuild after restoring model access. A partial seed may remain. Use the newest successful tag.
- If resources are tight, show existing comparisons and saved traces without reseeding. If the UI fails use the printed paths and API docs. If Docker is unavailable use the separate SQLite setup. The two setups have separate data and caches.
- Wait for terminal runs. Use Ctrl+C in each native terminal or `docker compose -p labdemo stop`. Restart with `docker compose -p labdemo up -d --wait` or the two native server commands. Do not remove volumes. See [recovery guidance](engineering-walkthrough.md) before changing interrupted runs.
