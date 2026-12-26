# Repository structure

Start in the [demo guide](interview-demo-guide.md) for operations or follow the [engineering walkthrough](engineering-walkthrough.md) for a request.

| Path | Responsibility |
|---|---|
| README.md, CONTRIBUTING.md, LICENSE | Entry point, contribution conventions and license |
| Makefile | Development shortcuts. Run explicit migrations before using the application |
| docker-compose.yml | Local service network, host ports, readiness checks and persistent database, upload and model volumes |
| .gitignore and each service's .dockerignore | Keep machine state out of Git and image contexts |
| docs/ | Current audit, walkthrough, matrix and guides. Uppercase specs, roadmap and design documents describe intended scope and conventions. Verify implementation against the matrix |
| backend/ | Python service and offline tooling. Run Poetry from here so absolute imports resolve |
| frontend/ | Next.js application. The public API address is compiled into the client |

## Backend

- `pyproject.toml` and `poetry.lock` define runtime and development packages. The Dockerfile installs the main set and exposes `main:app`. Keep the Docker CPU wheel and hash in sync with the lock on upgrades.
- `main.py` re-exports the application from `core/app.py`. Core configures middleware, errors, logging and database sessions. `config/` holds settings and the provider model registry.
- `api/v1.py` mounts routes for Worlds, documents, tasks, models, templates, experiments and runs. Health is mounted separately. `api/dependencies.py` wires repositories, services and sessions. `schemas/` defines request and response contracts.
- `models/` registers SQLAlchemy entities. `repositories/` wraps reads, writes, conditional run claims and vector queries. `alembic.ini`, `alembic/env.py` and `alembic/versions/` configure and evolve the schema including the default prompt and PostgreSQL function.
- `services/` handles World and task rules, upload, extraction, embedding, retrieval and query caching. Experiment and run services coordinate the evaluation engine, prompt builder, LLM adapter and judge. `execution/` defines graph state and manual recovery.
- `storage/uploads/` holds local files referenced by document metadata. Preserve this directory with the database. Docker mounts a volume there.
- `benchmark/` contains dataset loading, generation, experiment execution, metrics, charts, reports and historical outputs. New reports go to ignored `benchmark_results/`. `demo.py` seeds synthetic records via the application in a separate process.
- `tests/api/` and `tests/services/` cover HTTP contracts and service behavior. Top-level tests exercise models, migration, storage and pipeline behavior. `conftest.py` isolates settings, uploads, database sessions and provider calls.

## Frontend

- `app/layout.tsx`, `app/page.tsx` and `globals.css` provide the application frame, landing screen and styles. Next discovers route files by path, including dynamic ID directories.
- `app/worlds/`, `documents/` and `tasks/` manage inputs, retrieval previews and execution forms. `prompt-templates/` edits prompts. `experiments/` and `evaluation-runs/` expose comparisons and run details. Keep the separate `runs/`, `leaderboard/` and `settings/` routes even where functionality is limited.
- `components/` contains shells, theming, comparison charts, winner cards, prompt editing and shared UI controls. `hooks/` manages toast state. `lib/` holds API configuration and utilities. `types/` supplies ambient declarations.
- Package manifest and lock, Dockerfile, Next, TypeScript, ESLint, Prettier, Tailwind, PostCSS and UI generator configuration support installation, checking and builds.

## Cleanup inventory from 4be7de2

The same backend, frontend and documentation layers remain. Removed only the zero-byte `.github/PULL_REQUEST_TEMPLATE.md`. GitHub could discover it but it supplied no instructions and had no repository references. No files moved. The only additions are the demo loader and two guides.

Removed 14 unused imports across Alembic setup, benchmark loading and task generation, experiment and template models, task service and three tests. Retained the Uvicorn export, package initialization, model registration, Next route entry points, upload placeholder, migration history, planning documents, benchmark datasets and historical reports. No direct dependency was proven redundant across runtime, optional database drivers, CLI and development tooling. Both lockfiles remain unchanged.
