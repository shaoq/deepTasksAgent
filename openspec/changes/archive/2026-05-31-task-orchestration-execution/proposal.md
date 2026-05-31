## Why

Generated task plans need a runtime that can execute task DAGs predictably, record progress, pause for approvals, and call the right executor. This proposal turns stored plans into observable runs while keeping policy and registry checks in the service layer.

## What Changes

- Add task orchestration for plan DAG execution with ready queue, dependency resolution, parallelism limits, retry, cancellation, and pause states.
- Add run and task step lifecycle management with event emission and progress calculation.
- Add approval interruption support for policy-gated operations.
- Add execution adapters for registry executors and a Deep Agents-backed executor for complex multi-step task nodes.
- Add run creation, run detail, event stream, cancellation, approval, and retry APIs.

## Capabilities

### New Capabilities
- `task-orchestration`: DAG run lifecycle, dependency scheduling, progress events, approval pauses, cancellation, retries, and run APIs.
- `task-execution`: Policy-aware execution of task nodes through registered executors and Deep Agents-backed execution.

### Modified Capabilities

## Impact

- Depends on `intent-planning-service` for stored plans and task DAGs.
- Depends on `executor-registry-skills-mcp` for executor lookup and policy requirements.
- Uses `model-provider-config` transitively through registered executors and Deep Agents runtime.

## Dependencies

- `intent-planning-service`
- `executor-registry-skills-mcp`
