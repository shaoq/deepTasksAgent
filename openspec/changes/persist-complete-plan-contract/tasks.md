## 1. Storage Contract

- [x] 1.1 Add idempotent SQLite migration support for new plan and task fields.
- [x] 1.2 Add a `task_dependencies` table with canonical database task references and preserved node IDs.
- [x] 1.3 Backfill defaults for existing rows so old local databases remain readable.
- [x] 1.4 Introduce focused planning repository modules for plans, tasks, and dependency edges.
- [x] 1.5 Remove new direct planning SQL from API routers; route reads and writes through services and repositories.

## 2. Planning Persistence

- [x] 2.1 Persist original input, intent analysis, assumptions, and plan risk metadata.
- [x] 2.2 Persist task node IDs, task types, executor hints, inputs, expected outputs, acceptance criteria, and task risk metadata.
- [x] 2.3 Validate dependency-edge and task-node dependency consistency before commit.

## 3. API And Schema Round Trip

- [x] 3.1 Return complete plan metadata and dependency edges from plan retrieval APIs.
- [x] 3.2 Return complete task node fields instead of reconstructing partial defaults.
- [x] 3.3 Add tests proving generated plans round-trip through persistence without losing structured fields.
- [x] 3.4 Keep rich planning schemas in `schemas/planning.py` and avoid expanding generic entity buckets.

## 4. Verification

- [x] 4.1 Run `openspec validate --all --strict`.
- [x] 4.2 Run `pytest -q`.
