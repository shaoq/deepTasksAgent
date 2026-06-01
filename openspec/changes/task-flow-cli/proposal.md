## Why

DeepTasks currently exposes its main user flows through HTTP APIs, which makes local real-world usage depend on starting a service and manually composing multiple endpoint calls. A first-class CLI should let users plan, execute, continue, inspect, and intervene in task flows from natural workflow commands while preserving the same service-layer behavior used by the API.

## What Changes

- Introduce a formal `deeptasks` CLI surface for real usage, not a debug-only endpoint wrapper.
- Move service startup behind a `deeptasks serve` command while preserving the current bare `deeptasks` behavior as a compatibility alias during migration.
- Add user-flow commands for planning, executing, continuing, checking status, approving, denying, retrying, cancelling, and configuring local task execution.
- Add an application service layer that expresses user actions such as `plan_task`, `do_task`, `continue_run`, and `get_status`, so HTTP adapters and CLI adapters can share behavior.
- Add status views that present plans, runs, pending actions, task lists, progress, events, facts, artifacts, and summaries in user-facing terms.
- Support machine-readable JSON output for automation while defaulting to concise human-readable terminal output.
- Keep direct node-level operations out of the primary CLI surface unless needed as advanced flags or status details.

## Capabilities

### New Capabilities

- `task-flow-cli`: Defines the local command-line task flow interface, user-facing commands, status views, pending action lists, output modes, and CLI/application-service interaction model.

### Modified Capabilities

- `service-foundation`: Extends the local entrypoint requirement from service-only startup to a multi-command CLI that includes `serve` while maintaining startup compatibility.

## Impact

- Affected code:
  - `pyproject.toml` script entrypoint
  - `src/deeptasks/api/app.py` service startup entrypoint
  - new `src/deeptasks/cli/*` command modules
  - new or extended `src/deeptasks/core/*` application service for user task flows
  - existing core services for intent recognition, planning, run orchestration, management views, provider configuration, skill/tool/MCP configuration
- Affected behavior:
  - Users can operate common DeepTasks flows without composing HTTP calls manually.
  - HTTP routes and CLI commands should converge on the same application service behavior.
  - Existing `deeptasks` service startup remains compatible during the initial migration.
- Dependencies:
  - A CLI parser may be added if the project chooses Typer or Click; otherwise `argparse` can be used from the standard library.
  - Tests should cover CLI command behavior without requiring real LLM providers.
