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
