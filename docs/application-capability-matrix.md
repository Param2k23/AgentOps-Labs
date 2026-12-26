# Application capability matrix

Original means present at 6fe77cb. Paths in the table are relative to backend unless marked otherwise. Evidence is local. Mock responses establish wiring and accounting only.

| Capability | Origin and implementation | Evidence | Boundary |
|---|---|---|---|
| Python / FastAPI / SQLAlchemy | Original core/app.py create_app, core/database.py get_db, api/dependencies.py. Repaired engine injection | tests/api and test_pipeline.py | SQLite ASGI and local Docker only |
| Alembic / PostgreSQL | Repaired 6c61bde8544f and UUID seed in de47af914a0d, added run_trace and chunk_vectors | Fresh PostgreSQL 16.16 upgrade and seeded downgrade/re-upgrade passed | Isolated databases only |
| Worlds | Original services/world.py WorldService | tests/api/test_worlds.py and test_experiment | Logical grouping, no tenant authentication |
| Upload and extraction | Original services/document.py upload_document and services/extraction.py extract_text, new limits | test_upload_limits_and_world and test_experiment | Text smoke, no OCR or parser sandbox |
| Embeddings and RAG | Original services/embedding.py EmbeddingService and services/retrieval.py chunk_document, retrieve_chunks. Added thread offload, shared model and atomic replacement | tests/services/test_embedding.py real cached MiniLM, test_retrieval.py and test_rank SQLite | Character chunks, exact search |
| pgvector | Added models/document_chunk.py embedding_vector, repositories/document_chunk.py nearest | Live test_rank passed. Nine original JSON values preserved, cosine scores 1, 0 and -1 | No speed claims |
| Redis | Added services/query_cache.py query_vector | Live hit, miss, two-second expiry, isolation and outage fallback passed in the final review | Query cache only. A stopped service produced a shutdown DNS warning |
| Benchmark tasks | Original services/task.py TaskService, benchmark/task_generator.py generate_tasks_for_document. Added ownership checks | tests/api/test_tasks.py and test_upload_limits_and_world | Live task synthesis untested |
| LangGraph | Added execution/state.py RunState and services/evaluation_engine.py execute_run | tests/services/test_evaluation_engine.py, test_experiment | Deterministic graph, no autonomous tool loop |
| LiteLLM | Added services/llm.py LiteProvider.generate behind original LLMService and config/models.py registry | test_adapter, tests/services/test_llm.py | No live provider requests |
| Prompt templates | Original repositories/prompt_template.py and services/prompt_builder.py build | test_experiment and direct execute test | Compare by separate experiment, templates editable |
| Multi-model experiments | Original services/experiment.py create_experiment_and_run and get_experiment_summary, revised transaction and summaries | test_experiment with two models | BackgroundTasks runs in process |
| Tracing and recovery | Added traced, repositories/evaluation_run.py claim, execution/recover.py recover | test_failure_routing, test_recover and duplicate execute assertion | Terminal database write, no durable checkpoints |
| Automated judging and accuracy | Original services/judge.py JudgeResult and evaluate, revised repair accounting | tests/services/test_judge.py and test_experiment | Judge scores are subjective |
| Latency, usage, cost | Revised services/evaluation_engine.py persist and schemas/evaluation_run.py EvaluationRunResponse | test_execute_run_success and test_adapter | USD estimates require known pricing, failed attempts may lack usage |
| Benchmark reporting | Original benchmark/metrics_collector.py collect_platform_metrics and report_generator.py generate_reports, revised scope and output | test_benchmark_scope and test_experiment | Historical 30-run JSON has no detail rows. No live benchmark rerun |
| Next.js, React, TypeScript | Original frontend/app and frontend/components, added frontend/lib/api.ts | tsc, lint, production build and headless Edge retrieval and comparison | Two React hook warnings. Leaderboard and settings remain scaffold screens |
| Docker development | Revised both Dockerfiles and root docker-compose.yml | Both builds, four health checks, migration, browser access and restart passed | Linux x86_64 CPU image tested. Migrations are explicit |

The [interview rehearsal](interview-demo-guide.md) uses real MiniLM vectors, database writes and graph traces. The model responses and judge scores are fixtures. See the [review evidence](implementation-audit.md) for remaining limits.

For a complete file inventory including deletions use `git diff --name-status 6fe77cb HEAD` locally. Runtime uploads remain on disk and are ignored.
