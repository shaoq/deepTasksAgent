## Context

The planning schema already models rich task nodes, but the current storage layer only persists a subset of fields. This makes the plan response weaker than the generated plan and forces downstream components to infer missing execution and evaluation data.

## Goals / Non-Goals

**Goals:**
- Make persisted plans round-trip equivalent to generated plans for all execution-relevant fields.
- Separate model-local node IDs from database task IDs.
- Store dependency edges in a form the scheduler can consume without guessing.
- Preserve original user input and intent analysis for auditability.
- Start moving direct SQL for plan and task persistence behind focused repository modules.
- Keep the public Python package layout as `src/deeptasks`; optimize internal module boundaries only.

**Non-Goals:**
- Do not implement run orchestration in this change.
- Do not change provider or executor behavior.
- Do not introduce a remote database backend.
- Do not perform a broad directory move or package rename.

## Decisions

- Add structured JSON columns for plan and task fields that are naturally schema-shaped: `intent_analysis`, `risk`, `assumptions`, `executor_hint`, `inputs`, `expected_outputs`, and `acceptance_criteria`.
- Add `node_id` to tasks so API responses can preserve the model-generated DAG identity while internal joins use stable database IDs.
- Add a `task_dependencies` table with `from_task_id`, `to_task_id`, `from_node_id`, and `to_node_id` to make dependency semantics explicit.
- Keep JSON storage in SQLite for MVP rather than over-normalizing every nested field.
- Add read/write compatibility helpers so tests can seed older rows while new code emits complete responses.
- Introduce focused repository modules for planning persistence, such as `storage/repositories/plans.py`, `storage/repositories/tasks.py`, and `storage/repositories/dependencies.py`, rather than adding more direct SQL to routers.
- Keep planning-specific schema models in `schemas/planning.py`; avoid expanding `schemas/entities.py` with new rich plan fields.
- Keep routers thin: plan routers should call planning services, and planning services should call repositories.

## Risks / Trade-offs

- JSON columns reduce queryability -> acceptable for local MVP; expose typed Pydantic models at service/API boundaries.
- Existing persisted rows may lack new fields -> default missing JSON values to empty objects or arrays during migration.
- Dependency duplication between task node fields and edge table can drift -> validate consistency when persisting and reconstruct response from canonical edges.

## Migration Plan

- Add missing columns with idempotent migration statements.
- Create `task_dependencies` if missing.
- Backfill `node_id` from existing task IDs for old records.
- Keep existing `tasks.dependencies` readable during migration, then write canonical dependency edges for all new plans.
- Move planning persistence SQL incrementally into repository modules while preserving service behavior.
