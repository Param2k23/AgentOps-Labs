# Engineering walkthrough

Start in backend/tests/test_pipeline.py. Follow test_experiment into the modules below. Paths are relative to backend unless specified. The test substitutes the embedding batch and provider boundary. FastAPI, file extraction, SQL, graph routing, prompt expansion, schema validation, experiment aggregation and benchmark collection run as application code.

## 1. Input and storage

- `services/document.py` and `services/extraction.py` previously copied an unlimited stream and parsed it on the event loop. DocumentService.upload_document accepts a World and multipart file, maps the supported MIME to a storage suffix, counts bytes while hashing and extracts off the event loop. Empty, unreadable, NUL-containing and overlong text fails before insert. A failed write or parse cleans up its new file. MIME is client supplied. These checks do not sandbox parsers or bound decompression memory. Apply an ingress limit too.
- `api/routes/documents.py` previously printed indexing errors and returned success. Upload now returns 503 with the saved document ID on indexing failure. Use POST /api/v1/documents/{id}/chunks/rebuild to retry without re-uploading. Metadata and indexing remain separate commits. `services/task.py` verifies document ownership when creating a task. Task edits cannot change the parent IDs. `services/evaluation_run.py` checks supplied experiment and template links.
- `services/embedding.py` loads the encoder lazily under a lock and reuses it across requests. `services/retrieval.py` uses threads for encoding and cosine computation. Chunking splits 500 characters by default, reuses compatible identical text and sends a batch of replacement rows to `repositories/document_chunk.py`. The old per-row commit could leave a partial document. Replacement now commits after all rows are staged. Rebuilding intentionally replaces chunk identities. The separate reindex-all maintenance operation rewrites missing or differently labelled embeddings. Back up before explicitly running it.
- `services/query_cache.py` hashes World, document, checksum, update time, model and query. A hit returns a validated 384-element list. A changed identity misses immediately. Expiry removes obsolete keys. Redis failure falls back to local encoding. Caching only the query means rebuilding chunks cannot serve stale rankings. The cache still contains vectors, so use a private Redis instance. `tests/test_storage.py` covers isolation, outages and ranking.

## 2. Database rollout

The old `alembic/versions/20260726_1422_6c61bde8544f_add_experiments_table_and_relations.py` referenced absent objects. Fresh upgrades now create them if missing. Its downgrade removes the named FK and retains the table and column to avoid discarding existing records. Alembic will not replay a previously stamped revision.

1. Stop writers. Back up the database and upload directory. Record `poetry run alembic current`. On an isolated restore verify experiments, evaluation_runs.experiment_id and the migration chain. Resolve partially applied legacy DDL before proceeding.
2. `alembic/versions/run_trace.py` adds nullable trace and estimated_cost to match `models/evaluation_run.py` and `schemas/evaluation_run.py`. Existing runs retain nulls. Upgrade to run_trace for this intermediate stage.
3. For PostgreSQL have an administrator make vector available. Upgrade to head in a maintenance window. `alembic/versions/chunk_vectors.py` derives a stored vector(384) using agentlab_minilm. Adding a stored column may lock and rewrite the table and consumes extra disk. Inspect the counts of non-null JSON and derived vectors grouped by embedding_model on the restore. Verify rankings before switching traffic. Original JSON remains authoritative. Unsupported models, bad dimensions and zero vectors have no derived ranking. SQLite keeps a nullable compatibility column.
4. `models/document_chunk.py` defers the generated field. DocumentChunkRepository.nearest joins documents, filters ownership and model, orders by cosine distance then chunk index, and returns 1 minus distance. Exact top-K avoids index tuning assumptions. No performance improvement was measured. Use Alembic for PostgreSQL because metadata.create_all alone cannot install the function.
5. Roll back application writers together with schema changes. `poetry run alembic downgrade run_trace` removes the derived column and helper, leaving the extension and JSON intact. Export traces and costs before `poetry run alembic downgrade de47af914a0d` because that drops those fields. Restore the backup if validation fails. `tests/test_migrations.py` exercises the new revisions in both directions on temporary SQLite.

## 3. Execution and failure handling

`api/dependencies.py` now supplies the missing prompt repository. `services/experiment.py` validates the model list and commits the experiment and all runs together before scheduling. Each BackgroundTasks callback opens a new session and uses the same configured LLM factory as direct execution. The original callback always selected Gemini. Tasks are sequential within a response and can be lost on process exit.

`execution/state.py` defines RunState. `services/evaluation_engine.py` compiles the async StateGraph per service so its repositories stay session scoped. execute_run accepts a UUID and returns EvaluationRunResponse. The load node uses `repositories/evaluation_run.py` claim with a conditional UPDATE RETURNING. A second caller receives 400 before any model call. The context and retrieve nodes load the task and check document ownership. Empty search is distinct from a retrieval exception. The latter routes to fail. select_template chooses explicit or default. build uses the existing PromptBuilder and releases the read transaction before model work.

generate and judge receive transient text. No checkpoint store is configured. The traced wrapper records a whitelist of timings, counts, identity and errors. The final database update stores the preceding events alongside the run status and timestamps. Successful persistence duration is excluded. No trace survives a crash before the terminal write. Keep external LangSmith tracing disabled when processing private content.

On a generation rate limit the router permits one retry after one second. Timeouts can represent already accepted work, so they terminate. Other errors roll back the session before recording failure. If the database is down, even failure persistence can fail. After an interruption stop **all** API processes, inspect incomplete runs and use `poetry run python -m execution.recover` only if every running run and pending experiment run should be marked failed. It preserves standalone pending runs and never replays calls. Tests cover duplicate requests, recovery, failure routes and retry bounds.

## 4. Model accounting

`services/llm.py` keeps GeminiProvider and OpenRouterProvider as thin LiteProvider specializations. Registry IDs receive a LiteLLM provider prefix. Both LLMService entry points share a timed call. The former free-model fallback could misattribute an experiment. Each run now keeps its selected model. Unknown usage remains null. A positive response_cost is treated as a USD estimate. Missing or zero values are conservatively unknown. No billing reconciliation is implied.

`services/judge.py` validates bounded scores and handles fenced JSON. One schema repair can add a request. The previous code logged the raw response and combined only some fields. Successful repairs now combine counts, latency and known costs. Failed judge calls may leave only generation metadata. The judge defines hallucination_score as absence of hallucinations, so the highest score wins. No autonomous agent has permission to invoke tools.

## 5. Dry run and reporting

The HR fixture uploads “Leave is 14 days.” The query “How much leave?” retrieves one chunk. A custom template supplies it to two model configurations. Each mocked answer is “14 days”. The mocked judge supplies 90 and the two calls contribute 10 synthetic tokens per run. Comparison returns two completed rows and no cost winner. These assertions check data flow only.

`benchmark/metrics_collector.py` fetches each experiment via compare instead of filtering one global page. Missing, duplicate, unfinished or foreign details invalidate collection. A 101-row regression checks the all-timeout case. `benchmark/report_generator.py`, `charts.py` in that directory and `benchmark/config.py` route new reports to a unique directory and remove simulated cost charts. Historical files remain as evidence of the old behavior.

`../frontend/lib/api.ts` supplies one build-time API origin for the existing screens. `../frontend/Dockerfile` uses npm ci. `Dockerfile` exports the main lock in a separate stage, substitutes a hash-pinned matching CPU PyTorch wheel on x86_64, verifies runtime dependencies and starts Uvicorn. `../docker-compose.yml` supplies storage, PostgreSQL 16 with vector and optional Redis. Docker ignore files exclude local environments and uploads. A successful build checks routes and types but does not simulate browser interaction.

## 6. Interview rehearsal after 4be7de2

Run [the demo loader](interview-demo-guide.md) in its own process. It uses HTTPX ASGITransport with the configured application database. Both documents take the upload path. Each task previews the real ranking before experiment creation. LiteProvider.generate is patched inside the loader and a second mock blocks unexpected LiteLLM calls. The generator selects a canned answer from context. The mock judge assigns 85 to the approximate answer and 95 otherwise. Each run reports ten fixture tokens. The loader rejects missing retrieval, unfinished runs, absent traces or unexpected scores.

Open the printed comparison URL in the frontend. The server reads the same persisted rows over HTTP. Use the printed API paths to distinguish retrieved text from the trace, which records counts. A repeat adds records. It cannot resume a partial seed.

Compose waits for PostgreSQL readiness before starting the API and for API health before starting Next.js. Redis starts alongside PostgreSQL and remains optional for retrieval. The API health endpoint reports process availability. Check the actual schema with Alembic and use a retrieval request to exercise database and encoder access.
