## Context

The execution runtime records statuses, events, facts, and artifacts, but users still need a coherent answer to whether the task is complete. Evaluation must use concrete evidence first and LLM judgment only as one signal.

## Goals / Non-Goals

**Goals:**
- Provide completion and quality evaluation for runs and plans.
- Retrieve tasks, runs, progress, events, facts, artifacts, and evaluations through management APIs.
- Report missing items, residual risks, and recommended next action.
- Support optional model-backed evaluation through the model provider factory.

**Non-Goals:**
- Build a frontend UI.
- Implement human annotation workflows.
- Replace deterministic evidence checks with LLM-only judgment.

## Decisions

- Combine deterministic evidence with optional LLM review for final evaluation.
- Use acceptance criteria from task plans as the primary contract for completion.
- Store evaluations as immutable records tied to a run so future re-evaluation does not overwrite historical results.
- Keep artifact storage local and reference artifacts through metadata paths or content references.
- Expose progress as both raw events and summarized task/run state.

## Risks / Trade-offs

- LLM evaluation can be subjective -> keep evidence, missing items, and scores visible separately.
- Artifact content can be large -> store metadata and references rather than always embedding content in API responses.
- Completion can be ambiguous for open-ended tasks -> include recommendation values such as complete, continue, or needs_review.

## Migration Plan

- Implement after task orchestration is available.
- Use existing run, step, event, fact, and artifact repositories.
- Add evaluation records and management API routes without changing execution behavior.
