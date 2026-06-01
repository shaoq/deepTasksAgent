## 1. Run And Step Model

- [x] 1.1 Add plan-level run support with `runs.plan_id`.
- [x] 1.2 Add task-linked step support with `steps.task_id`, attempt, input, output, error, and approval fields.
- [x] 1.3 Update run creation to create one run and one pending step per task.
- [x] 1.4 Add focused run, step, and event repository methods used by orchestration services.
- [x] 1.5 Keep run and step API response schemas separate from generic entity models when adding orchestration-specific fields.

## 2. Scheduling And Orchestration

- [x] 2.1 Update scheduler to operate on run steps and canonical task dependency edges.
- [x] 2.2 Add `OrchestrationService` to coordinate scheduling, execution, and final run status.
- [x] 2.3 Start local background orchestration after run creation.
- [x] 2.4 Keep scheduler free of executor invocation and run creation responsibilities.
- [x] 2.5 Add a local worker entrypoint that delegates to `OrchestrationService`.

## 3. Lifecycle Operations

- [x] 3.1 Update cancellation to stop scheduling and mark active cancellable steps as `cancelled`.
- [x] 3.2 Update approval flow to pause and resume the specific blocked step.
- [x] 3.3 Update retry flow to reset failed steps for another attempt.

## 4. APIs And Progress

- [x] 4.1 Update run creation API to return one run with initialized steps.
- [x] 4.2 Update run detail, events, and progress APIs for plan-level runs.
- [x] 4.3 Update management summaries to derive progress from a run's steps.

## 5. Verification

- [x] 5.1 Add tests for single-run creation from multi-task plans.
- [x] 5.2 Add tests for dependency ordering and parallelism at the step level.
- [x] 5.3 Add tests for approval pause, cancellation, retry, and final run state.
- [x] 5.4 Run `openspec validate --all --strict` and `pytest -q`.
