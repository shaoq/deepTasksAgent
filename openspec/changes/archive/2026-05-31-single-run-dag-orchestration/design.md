## Context

The current implementation has separate services for runs, scheduling, execution, and progress, but no cohesive orchestration loop. Runs are tied directly to individual tasks, which makes plan-level progress, cancellation, retry, and evaluation ambiguous.

## Goals / Non-Goals

**Goals:**
- Make one run represent one plan execution.
- Create pending steps for all tasks at run creation.
- Schedule only dependency-ready steps.
- Keep run and step state transitions observable through events.
- Support approval pauses and cancellation without invoking blocked executors.
- Clarify orchestration module boundaries so run state, scheduling, execution, and progress do not collapse into one service.
- Define a local worker boundary for background execution without embedding runtime-loop logic in routers.

**Non-Goals:**
- Do not introduce a distributed worker queue.
- Do not implement advanced retry policies beyond explicit retry operations.
- Do not change plan-generation behavior.
- Do not rename the top-level `deeptasks` package or move the project away from `src/deeptasks`.

## Decisions

- Add `plan_id` to `runs` and `task_id` to `steps`, making `steps` the unit of task execution.
- Introduce `OrchestrationService` as the coordinator between `RunService`, `DAGScheduler`, and `ExecutionService`.
- Use FastAPI background tasks or an equivalent local async loop for MVP execution.
- Treat `paused` as a run state caused by approval-gated steps, not as an error.
- Preserve event-sourcing style observability: every run/step lifecycle transition emits an event.
- Calculate run terminal status from step terminal statuses: all completed -> completed; any failed with no retry pending -> failed; cancelled run -> cancelled.
- Keep `RunService` focused on run creation, lifecycle transitions, cancellation, approval, retry, and read operations.
- Keep `DAGScheduler` focused on dependency readiness and parallelism decisions; it should not create runs or invoke executors.
- Keep `ExecutionService` focused on policy checks, executor invocation, and normalized execution results; it should not own DAG traversal.
- Place local background runner concerns in `workers/local_runner.py` or an equivalent worker module; the worker should call `OrchestrationService` rather than contain business logic.
- Add orchestration-specific schemas in `schemas/orchestration.py` when run, step, and progress responses outgrow generic entity models.

## Risks / Trade-offs

- Background execution in-process can be interrupted by service shutdown -> acceptable for local MVP; persist state so runs can be inspected and retried.
- Changing run semantics may break tests and API assumptions -> update tests and document the new single-run response shape.
- Parallel execution can create SQLite write contention -> keep bounded parallelism and short transactions.

## Migration Plan

- Add nullable `plan_id` to `runs` and nullable `task_id` plus execution result fields to `steps`.
- For old rows, infer `plan_id` by joining run task to task plan where possible.
- Update APIs and tests to create one run per plan.
- Keep read APIs tolerant of legacy rows until local databases can be recreated or migrated.
- Move direct run, step, and event SQL behind focused repositories as lifecycle behavior is changed.
