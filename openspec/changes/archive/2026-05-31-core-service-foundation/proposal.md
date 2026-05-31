## Why

The project needs a stable local service foundation before agent planning, execution, and management capabilities can be implemented safely. Establishing the API, configuration, storage, event, and policy primitives first gives later proposals a common contract and reduces integration churn.

## What Changes

- Add a Python FastAPI application foundation for a single-user local tool.
- Add configuration loading with environment-variable overrides for secrets and runtime settings.
- Add SQLite-backed persistence for plans, tasks, runs, events, facts, artifacts, and configuration records.
- Add shared domain models and status enums used by later intent, planning, execution, and evaluation changes.
- Add a local execution policy model for shell, filesystem, network, approval, timeout, and budget controls.
- Add health and metadata API endpoints for service readiness checks.

## Capabilities

### New Capabilities
- `service-foundation`: Core API service, configuration, storage, domain model, event log, and local execution policy foundation.

### Modified Capabilities

## Impact

- Creates the initial Python application structure, dependency management, and test foundation.
- Adds local SQLite database support and migration/bootstrap behavior.
- Provides shared contracts required by `model-provider-config`, `intent-planning-service`, `executor-registry-skills-mcp`, `task-orchestration-execution`, and `completion-evaluation-management`.

## Dependencies

- None. This is the root proposal for the parallel implementation plan.
