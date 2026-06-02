# API Alignment Notes

## Task 5.1: Routes that can delegate to TaskFlowService

The following HTTP routes currently use core services directly and could
optionally adopt `TaskFlowService` for equivalent behaviour:

| Route | Current Service | TaskFlowService Method |
|---|---|---|
| `POST /plans/` | PlanningService | `plan_task()` |
| `POST /runs/` | RunService + local_runner | `do_task(execute=True)` |
| `POST /runs/{id}/approve` | RunService | `approve()` |
| `POST /runs/{id}/retry` | RunService | `retry()` |
| `POST /runs/{id}/cancel` | RunService | `cancel()` |

## Task 5.2: Decision

The HTTP routes remain on core services for now because:

1. **Response contracts**: HTTP routes return typed FastAPI response models
   (`PlanResponse`, `RunResponse`). `TaskFlowService` returns plain dicts
   optimised for CLI consumption. Changing this would require a shared
   response mapping layer.
2. **Background tasks**: `POST /runs/` uses FastAPI's `BackgroundTasks` for
   async scheduling. The CLI path uses direct `await run_once()`.
3. **Enrichment**: HTTP routes enrich responses with evaluation metadata,
   recovery metadata, and step evaluations that the CLI does not need.

Both paths use the same underlying core services (`PlanningService`,
`RunService`, `OrchestrationService`) so they are already consistent at the
service layer.

**Future improvement**: Add a shared response adapter that both HTTP and CLI
paths can use, then gradually adopt `TaskFlowService` in HTTP routes.

## Task 5.3: Adapter-level tests

See `tests/unit/test_cli_adapters.py` for tests proving CLI and HTTP paths
use equivalent core-service behaviour.
