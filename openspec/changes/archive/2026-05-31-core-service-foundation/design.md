## Context

The repository currently has OpenSpec metadata but no application code. The target system is a single-user local Python API service that can later host intent recognition, task planning, execution orchestration, executor configuration, and progress management. Later proposals must not invent separate storage, event, status, or configuration primitives.

## Goals / Non-Goals

**Goals:**
- Establish a FastAPI service with a clear package layout.
- Provide local configuration loading from files plus environment-variable secret references.
- Provide SQLite persistence for core entities and append-only run events.
- Define shared Pydantic schemas and storage models for plans, tasks, runs, facts, artifacts, and execution policies.
- Provide a testable repository/service boundary for later modules.

**Non-Goals:**
- Implement LLM provider calls.
- Implement intent recognition or plan generation.
- Implement task execution, Deep Agents, MCP, or SKILL.md loading.
- Implement a frontend UI or multi-user authentication.

## Decisions

- Use FastAPI for the API surface because the application is API-first and Python-native.
- Use Pydantic v2 for request/response/domain schemas because it provides strong validation for structured agent outputs and config data.
- Use SQLite as the first storage backend because the product is scoped as a local single-user tool. Keep repository interfaces storage-agnostic enough to migrate to PostgreSQL later.
- Store secrets as environment-variable references instead of plaintext config values.
- Use append-only events for progress and auditing. Derived progress can be computed from task/run state plus the event stream.
- Model execution policy in the foundation layer so later executors cannot bypass approval, timeout, and permission decisions.

## Risks / Trade-offs

- SQLite limits concurrent writes -> use a simple local execution model and keep repository boundaries ready for a later backend swap.
- A local single-user service can still perform risky operations -> require explicit policy checks before shell, filesystem write, external write, or destructive actions.
- Over-modeling too early could slow the MVP -> define only shared primitives needed by the accepted proposal set.

## Migration Plan

- Add application scaffolding and tests in one change.
- Initialize SQLite tables automatically for local development.
- Keep all later proposals depending on these shared models rather than duplicating state definitions.
