## Context

DeepTasks currently has a local FastAPI service entrypoint (`deeptasks`) and thin HTTP routers over core services for intent recognition, planning, execution, provider configuration, and management views. This is useful for API clients, but normal local usage still requires starting the service and manually composing endpoint calls.

The CLI should become the primary local operation surface for real task flows. It should not be a debug-only mirror of HTTP endpoints. Users should be able to express a goal, inspect the resulting plan, execute or continue work, view status, approve or deny blocked work, retry failures, cancel runs, and configure the local runtime.

## Goals / Non-Goals

**Goals:**

- Provide a concise `deeptasks` command surface centered on user workflows.
- Keep HTTP routes and CLI commands consistent by sharing application services instead of duplicating business logic.
- Preserve existing service startup behavior while introducing `deeptasks serve`.
- Present status in user-facing concepts: plans, runs, actions, progress, task lists, events, facts, artifacts, and summaries.
- Support both human-readable terminal output and JSON output for automation.
- Keep command count small and avoid one command per API endpoint.

**Non-Goals:**

- Build an interactive TUI.
- Replace the HTTP API.
- Expose every repository or management endpoint as a top-level CLI command.
- Require a running HTTP server for local CLI usage.
- Require real model-provider calls in CLI unit tests.

## Decisions

### Use a workflow-oriented CLI surface

The CLI will expose a small set of user actions:

- `deeptasks serve`
- `deeptasks plan "<goal>"`
- `deeptasks do "<goal>"`
- `deeptasks continue [<run-id>|--latest]`
- `deeptasks status [<id>|--latest|--plans|--runs|--actions]`
- `deeptasks approve <id>`
- `deeptasks deny <id> --reason "..."`
- `deeptasks retry <run-id>`
- `deeptasks cancel <run-id>`
- `deeptasks config ...`

Alternative considered: expose `intent analyze`, `plan create`, `run create`, `run events`, and other node-level commands. That would mirror APIs too closely and make the CLI a command-line API client instead of a practical local task tool.

### Add an application service layer for user actions

Add a service layer that composes existing services into user workflows, for example:

- `plan_task`
- `do_task`
- `continue_run`
- `get_status`
- `approve`
- `deny`
- `retry`
- `cancel`
- `check_config`

HTTP routers can gradually adopt this layer where their semantics match. CLI commands should call this layer directly rather than calling routers or HTTP endpoints.

Alternative considered: make the CLI call HTTP. This maximizes protocol fidelity but keeps the requirement to start the service and adds network/protocol friction to local use. HTTP-backend verification can be added later if needed, but the default local CLI path should call shared services directly.

### Preserve startup compatibility

`deeptasks serve` becomes the explicit service command. The existing bare `deeptasks` behavior should continue to start the service during the first migration so scripts and developer habits do not break. A future change can make bare `deeptasks` print help or default status if that is desired.

Alternative considered: immediately change bare `deeptasks` to the new CLI root. That is cleaner long-term but risks breaking current service startup usage.

### Model status as a user-facing read model

`deeptasks status` should aggregate data into practical views instead of exposing table names directly:

- Plans: planned work items and approval state.
- Runs: execution attempts and progress.
- Actions: pending plan approvals, run approvals, retry decisions, and blocked work.
- Details: task list, step list, progress, events, facts, artifacts, evaluation, and summary for a selected ID.

This read model can reuse existing management, progress, evaluation, and repository code while providing a stable CLI shape.

### Use deterministic tests with mocked providers

CLI tests should exercise command parsing, application-service orchestration, output formatting, and exit codes using mocked model providers and temporary SQLite databases. They should not require live LLM credentials.

## Risks / Trade-offs

- CLI and HTTP behavior drift -> Mitigate by sharing application services and adding tests that exercise both adapters for the same user action where feasible.
- Command surface grows too quickly -> Mitigate by keeping top-level commands workflow-oriented and putting detailed node data behind `status` sections or JSON output.
- Bare `deeptasks` compatibility creates ambiguity -> Mitigate by documenting `deeptasks serve` as the explicit service command and preserving bare startup only as a compatibility alias.
- Status aggregation becomes expensive over time -> Mitigate with bounded default listings, explicit filters, and repository-level queries for recent plans/runs/actions.
- Provider-dependent flows fail in local environments -> Mitigate with `deeptasks config check`, clear errors, and deterministic tests using mocked providers.

## Migration Plan

1. Add the CLI package and command parser.
2. Move service startup behind a reusable `serve` function while preserving the existing `deeptasks` script behavior.
3. Add the application service layer for workflow commands.
4. Implement status read models and output formatting.
5. Add workflow commands incrementally: `plan`, `do`, `status`, intervention commands, then `config`.
6. Add tests for command parsing, service calls, output, and compatibility startup behavior.
7. Update README with the new primary CLI flows and the explicit `deeptasks serve` command.

Rollback is straightforward because this change does not require schema changes: keep the previous `deeptasks` script target or route the CLI root back to service startup.

## Open Questions

- Which CLI parser should be used: standard-library `argparse` for zero dependency, or Typer/Click for stronger command ergonomics?
- Should `deeptasks do "<goal>"` execute by default or require `--execute` after planning? The safer initial default is to plan only unless execution is explicitly requested.
- Should HTTP routes adopt the new application service layer immediately, or should that be phased in after the CLI is stable?
