## Why

The application's first user-facing intelligence layer must decide whether free-form user input is taskable and, when confidence is high enough, produce an executable task plan. Separating intent recognition and planning from execution keeps automation controlled and inspectable.

## What Changes

- Add structured intent recognition for taskable, question, config request, management query, ambiguous, and unsafe input categories.
- Add confidence thresholds that decide whether to ask for clarification, draft a plan, create a formal plan, or allow automatic execution readiness.
- Add task plan generation as a DAG with dependencies, executor hints, expected outputs, acceptance criteria, and risk metadata.
- Add API endpoints for analyzing intent, creating plans, reading plans, and approving plans.
- Add planner output validation so execution receives normalized task nodes rather than raw LLM text.

## Capabilities

### New Capabilities
- `intent-recognition`: Structured user input classification, confidence scoring, risk detection, and clarification handling.
- `task-planning`: Task DAG generation, dependency modeling, executor selection hints, acceptance criteria, and plan approval readiness.

### Modified Capabilities

## Impact

- Depends on `core-service-foundation` for storage, APIs, statuses, policy metadata, and plan/task records.
- Depends on `model-provider-config` for model access.
- Provides plans consumed by `task-orchestration-execution`.

## Dependencies

- `core-service-foundation`
- `model-provider-config`
