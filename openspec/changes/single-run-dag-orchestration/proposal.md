## Why

Run creation currently creates one queued run per task and does not initialize steps or start dependency-aware execution. This diverges from the intended model where one run represents one plan execution with many schedulable task steps.

## What Changes

- Redefine a run as one execution attempt for an approved or execution-ready plan.
- Initialize one step per task node when a run is created.
- Add an orchestration service that schedules ready steps according to DAG dependencies and parallelism limits.
- Update cancellation, approval, retry, and progress semantics around run-level and step-level state.
- Ensure cancellable steps are marked `cancelled`, not `failed`.

## Capabilities

### New Capabilities

### Modified Capabilities
- `task-orchestration`: Use a single run with multiple task steps and a real scheduling loop.
- `task-execution`: Connect policy-aware execution to step lifecycle updates and persisted execution results.
- `task-management`: Report progress from one run's step set instead of aggregating multiple task-runs.

## Impact

- Affects run and step database schema, run APIs, scheduler, execution lifecycle, progress calculation, and tests.
- Changes `POST /runs/` response shape toward a single `run_id` with initialized steps.
- Requires migration or compatibility handling for existing local run rows.
