## Why

Users need to know what happened, what was produced, whether tasks are complete, and what remains. Completion evaluation and management APIs turn raw run execution into an inspectable local task management experience.

## What Changes

- Add fact and artifact management views linked to runs and task steps.
- Add completion evaluation combining task status, acceptance criteria, executor evidence, artifacts, facts, and optional LLM review.
- Add task, progress, run result, and evaluation APIs for local management.
- Add missing item, residual risk, recommendation, and quality score reporting.
- Add final result summaries suitable for API consumers or a future UI.

## Capabilities

### New Capabilities
- `completion-evaluation`: Evidence-based completion scoring, quality scoring, missing item detection, residual risk reporting, and final recommendations.
- `task-management`: Task, run, progress, fact, artifact, and evaluation retrieval APIs for local management.

### Modified Capabilities

## Impact

- Depends on `task-orchestration-execution` for runs, steps, events, facts, and artifacts produced during execution.
- Depends on `model-provider-config` for optional LLM-based evaluation.
- Completes the first end-to-end MVP management surface.

## Dependencies

- `task-orchestration-execution`
- `model-provider-config`
