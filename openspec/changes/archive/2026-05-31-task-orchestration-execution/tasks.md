## 1. Orchestration Runtime

- [x] 1.1 Implement run creation from approved or execution-ready plans.
- [x] 1.2 Implement dependency-aware DAG scheduler with configurable parallelism.
- [x] 1.3 Implement run, step, pause, cancellation, failure, and completion state transitions.

## 2. Event And Progress Handling

- [x] 2.1 Emit events for all significant run and step lifecycle changes.
- [x] 2.2 Implement derived progress calculation from task steps and events.
- [x] 2.3 Add event polling or SSE endpoint for run progress.

## 3. Execution

- [x] 3.1 Implement common executor invocation contract integration.
- [x] 3.2 Enforce execution policy before executor invocation.
- [x] 3.3 Implement approval pause and resume flow.
- [x] 3.4 Implement Deep Agents-backed executor adapter.

## 4. API

- [x] 4.1 Add run creation and detail endpoints.
- [x] 4.2 Add cancellation, approval, and retry endpoints.
- [x] 4.3 Add run event endpoint.

## 5. Verification

- [x] 5.1 Add scheduler tests for dependency ordering and parallelism limits.
- [x] 5.2 Add policy pause and approval flow tests.
- [x] 5.3 Add executor failure and retry tests using mocked executors.
- [x] 5.4 Add API tests for run lifecycle endpoints.
