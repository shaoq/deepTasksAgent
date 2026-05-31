## Context

The service must turn user input into structured work only when the intent is sufficiently clear. Planning should be automatic when confidence is high, but execution should remain gated by policy and risk.

## Goals / Non-Goals

**Goals:**
- Produce structured intent analysis with confidence, category, goal, constraints, missing information, risk level, and execution recommendation.
- Generate task plans as DAGs with task nodes, dependencies, executor hints, and acceptance criteria.
- Persist plans and expose approval endpoints.
- Validate LLM outputs before storing them.

**Non-Goals:**
- Execute any task node.
- Load SKILL.md or MCP tools directly.
- Provide a frontend planning UI.

## Decisions

- Use model-backed structured output for intent and planning, with schema validation and fallback error reporting.
- Use thresholds for behavior: below clarification threshold asks questions, mid confidence creates draft plans, high confidence creates formal plans, and execution readiness requires a higher threshold plus policy approval.
- Persist both the original user input and normalized analysis/plan output for auditability.
- Store executor selection as hints, not hard commitments, because the execution registry may change before run time.
- Represent dependencies as a DAG and reject cycles during plan creation.

## Risks / Trade-offs

- LLM output may be overconfident -> require schema validation, risk metadata, and approval gates.
- Plans can become stale if executors change -> resolve executor hints at run time through the registry.
- Ambiguous user input may still generate plausible plans -> store missing information and ask clarification when confidence is low.

## Migration Plan

- Implement after foundation and model provider configuration.
- Keep orchestration separate so generated plans can be reviewed before any side effect occurs.
- Later execution proposal consumes stored plan DAGs.
