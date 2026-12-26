# Implementation audit at 6fe77cb5e54db22eb7345d4657c62905779e0ff5

Clean main before branching. The last merges added experiments, prompt comparison and benchmarking. The README and planning documents describe a broader target than the application implements.

FastAPI routes depend on async SQLAlchemy repositories. Alembic seeds the default prompt. World, document, task, template and experiment screens call REST. Upload extracts PDF, Word and text, then splits characters and stores JSON embeddings. NumPy ranks in memory. BackgroundTasks opens a separate session per model. The direct execution dependency omits the prompt repository. Both paths depend on custom provider code. There is no autonomous tool loop, graph, stage trace, vector search or Redis client. Compose advertises Redis and plain Postgres. The API image installs dev packages and exits.

The current lock omits sentence-transformers and depends on transitive NumPy and Pydantic. SQLite needs dev-only aiosqlite. No source use found for pandas or tqdm as direct dependencies or the eight empty packages. Three tracked uploads bypass existing ignore rules. Keep the local files. Tests use SQLite metadata without migration seeds, old provider arguments and incomplete engine fixtures.

Risks include read-before-write claims, swallowed retrieval and background errors, blocking encoding, per-chunk commits, unbounded upload size, MIME-only checks, cross-World task links, raw judge logging and incomplete retry usage. Gemini estimates tokens from words. Free-model fallback can change experiment identity. Summary uses token count as price and omits timeouts and rate limits. Historical JSON reports 30 runs with no details. Filtering one global page can produce this discrepancy. The historical cause cannot be proven. Chart costs use an arbitrary multiplier.

Baseline on Python 3.12.11 with the Poetry lock and isolated SQLite. Ruff reported 718 findings. Strict mypy stopped on duplicate module paths. Compose config passed but Docker Engine was unavailable. Next lint and build failed on unused err and explicit any with two hook warnings. Concurrent tsc raced generated Next types.

Plan in dependency order
1. Repair manifest, lock, ignored artifacts and package layout.
2. Route direct and experiment evaluation through an atomic graph with typed state, a shared provider and persisted safe events.
3. Scope benchmark details by experiment, correct metrics and fix browser configuration.
4. Add derived PostgreSQL vectors with JSON retained, optional Redis query cache and isolated workflow tests. Keep background work process-local until durable delivery is designed.

Standalone tsc passed. Pytest collected 48 with 40 passed, 5 failed (execute, two embeddings, two LLM signatures), 3 engine fixture errors.

## Live storage verification after 93c8a03

Docker Desktop Engine 29.6.2 ran PostgreSQL 16.16 with pgvector 1.0.0 and Redis 7.4.12 under the separate agentverify93 project. Only loopback ports and fresh verification data were used. No existing volume was reused.

The first fresh asyncpg upgrade failed at de47af914a0d. Its prompt seed passed a VARCHAR to a UUID column. Binding a UUID through SQLAlchemy fixed the upgrade through chunk_vectors. Databases already past that revision do not replay the seed.

A second database started at de47af914a0d. It contained parallel, orthogonal and opposite vectors plus a short array, SQL null, zero vector, other model, JSON null and nonnumeric array. After upgrade all nine original JSON values matched their snapshots. Only the three compatible vectors were populated. Their cosine similarities were 1, 0 and -1. Downgrading to de47af914a0d preserved all nine originals and re-upgrading succeeded. The repository test also checked top two and an unrelated World.

A separate Redis probe counted encoder calls. A miss followed by a hit encoded once. A two-second TTL expired, and the next lookup recomputed. Changing document, World or checksum caused independent misses. With the test container stopped, a connection refusal led to one successful local encoding. During concurrent Docker builds one live hit assertion instead saw two encodings. The short socket timeout and machine load are possible causes. No cache behavior or timeout was changed.

Running the storage tests alone exposed an ordering dependency. SQLite metadata was empty until another module imported the models. The fixture now registers them before creating tables.

The frontend Docker image built successfully in an isolated workspace builder. The backend image build stopped when the PyTorch download ended early. Container startup, health checks, the container smoke test and a clean full-suite rerun with live services were deferred. The earlier suite counts below describe 93c8a03.

## Earlier verification at 93c8a03

Python 3.12.11 and Poetry 2.4.1 installed the lock. Poetry check --lock passed with metadata deprecation warnings. Pytest collected 61, with 59 passed, zero failed and two skipped (isolated live PostgreSQL and Redis). The original embedding tests used cached real MiniLM weights offline. The end-to-end test used deterministic vectors and model calls. No live provider, browser session or paid benchmark was run.

Next typecheck, lint and build passed. The build generated 14 static pages. Two hook dependency warnings remain in the experiment detail and task run modal. Compose config passed. Docker Engine was unreachable and local postgres and redis server executables were unavailable. The database upgrade exposed a missing experiments table and experiment_id column in the original chain. Fresh SQLite upgrade and rollback passed after repair.

Ruff still reports 536 findings across the backend, down from 718. Default strict mypy still stops on the duplicate config.settings module path. A diagnostic run using explicit package bases and skipped imports reported 350 errors in 62 files during implementation. This is not a directly comparable baseline. Review included repository inventory, dependency and import scans, targeted code and history inspection and test execution. It did not include a line-by-line review of every planning document, generated lock entry or binary artifact.

## Changed files

A means added, M modified and D removed from the Git index. The three PDF paths are grouped to avoid publishing upload identifiers. Their original files were verified on disk. Run git diff --name-status 6fe77cb HEAD for the exact local paths.

- M  .gitignore
- M  README.md
- A  backend/.dockerignore
- M  backend/Dockerfile
- D  backend/agents/__init__.py
- M  backend/alembic/versions/20260726_1422_6c61bde8544f_add_experiments_table_and_relations.py
- A  backend/alembic/versions/chunk_vectors.py
- A  backend/alembic/versions/run_trace.py
- D  backend/analytics/__init__.py
- M  backend/api/dependencies.py
- M  backend/api/routes/documents.py
- M  backend/api/routes/tasks.py
- M  backend/benchmark/charts.py
- M  backend/benchmark/config.py
- M  backend/benchmark/metrics_collector.py
- M  backend/benchmark/report_generator.py
- M  backend/benchmark/run_benchmark.py
- M  backend/config/models.py
- M  backend/config/settings.py
- M  backend/core/database.py
- D  backend/evaluation/__init__.py
- A  backend/execution/recover.py
- A  backend/execution/state.py
- D  backend/middleware/__init__.py
- M  backend/models/document_chunk.py
- M  backend/models/evaluation_run.py
- M  backend/models/task.py
- M  backend/poetry.lock
- M  backend/pyproject.toml
- M  backend/repositories/document_chunk.py
- M  backend/repositories/evaluation_run.py
- D  backend/retrieval/__init__.py
- M  backend/schemas/evaluation_run.py
- M  backend/services/document.py
- M  backend/services/embedding.py
- M  backend/services/evaluation_engine.py
- M  backend/services/evaluation_run.py
- M  backend/services/experiment.py
- M  backend/services/extraction.py
- M  backend/services/judge.py
- M  backend/services/llm.py
- A  backend/services/query_cache.py
- M  backend/services/retrieval.py
- M  backend/services/task.py
- M  backend/tests/api/test_evaluation_runs.py
- M  backend/tests/conftest.py
- M  backend/tests/services/test_evaluation_engine.py
- M  backend/tests/services/test_retrieval.py
- A  backend/tests/test_migrations.py
- A  backend/tests/test_pipeline.py
- A  backend/tests/test_storage.py
- D  backend/utils/__init__.py
- D  backend/workers/__init__.py
- M  docker-compose.yml
- M  docs/API_SPEC.md
- M  docs/ARCHITECTURE.md
- M  docs/DATABASE.md
- A  docs/application-capability-matrix.md
- A  docs/engineering-walkthrough.md
- A  docs/implementation-audit.md
- A  frontend/.dockerignore
- M  frontend/Dockerfile
- M  frontend/app/documents/create-document-modal.tsx
- M  frontend/app/documents/page.tsx
- M  frontend/app/documents/upload-document-modal.tsx
- M  frontend/app/evaluation-runs/[id]/page.tsx
- M  frontend/app/evaluation-runs/create-evaluation-run-modal.tsx
- M  frontend/app/evaluation-runs/page.tsx
- M  frontend/app/experiments/[id]/page.tsx
- M  frontend/app/experiments/page.tsx
- M  frontend/app/prompt-templates/page.tsx
- M  frontend/app/tasks/[id]/edit-task-form.tsx
- M  frontend/app/tasks/[id]/page.tsx
- M  frontend/app/tasks/[id]/run-evaluation-modal.tsx
- M  frontend/app/tasks/create-task-modal.tsx
- M  frontend/app/tasks/page.tsx
- M  frontend/app/tasks/test-retrieval-modal.tsx
- M  frontend/app/worlds/create-world-modal.tsx
- M  frontend/app/worlds/page.tsx
- M  frontend/components/prompt-templates/PromptEditor.tsx
- A  frontend/lib/api.ts
- D  backend/storage/uploads/*.pdf (three index entries only)
