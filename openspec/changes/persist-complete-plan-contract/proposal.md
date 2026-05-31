## Why

Generated plans currently lose important structured fields when persisted and retrieved, including executor hints, expected outputs, acceptance criteria, risk metadata, original input, and intent analysis. This prevents execution and evaluation from relying on the plan as the durable contract.

## What Changes

- Persist the full generated plan contract, including plan-level metadata and task-node details.
- Store dependency edges unambiguously using database task identifiers while preserving model-generated node identifiers for auditability.
- Return persisted plans through APIs without dropping executor hints, inputs, expected outputs, acceptance criteria, risks, assumptions, approval notes, or dependency edges.
- Add validation to keep task-node dependencies and dependency-edge records consistent.

## Capabilities

### New Capabilities

### Modified Capabilities
- `task-planning`: Persist and retrieve the complete task DAG contract instead of only basic task fields.
- `service-foundation`: Extend local persistence to store structured plan and task-node fields required by planning, orchestration, and evaluation.

## Impact

- Affects plan/task database schema, planning service persistence, plan API responses, and tests.
- Enables later orchestration and evaluation changes to consume acceptance criteria, executor hints, and dependency edges from storage.
- May require a lightweight local migration for existing SQLite databases.
