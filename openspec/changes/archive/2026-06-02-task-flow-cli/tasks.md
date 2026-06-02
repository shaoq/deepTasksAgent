## 1. CLI Foundation

- [x] 1.1 Add a `deeptasks.cli` package with command parsing, shared command context, output mode handling, and top-level help.
- [x] 1.2 Refactor service startup into a reusable serve function that can be called by `deeptasks serve`.
- [x] 1.3 Update the project script entrypoint so `deeptasks serve` starts the FastAPI service while the existing bare `deeptasks` startup path remains compatible.
- [x] 1.4 Add CLI output helpers for human-readable summaries, tabular lists, JSON output, and non-zero error exits.

## 2. Shared Application Services

- [x] 2.1 Add an application service for task-flow actions that composes existing intent, planning, run, orchestration, progress, evaluation, and management services.
- [x] 2.2 Implement `plan_task` to analyze a goal, generate a plan, persist it, and return a user-facing plan summary.
- [x] 2.3 Implement `do_task` to plan and optionally execute a goal while stopping at approval boundaries.
- [x] 2.4 Implement `continue_run` to continue a specified or latest continuable run through the local runner.
- [x] 2.5 Implement intervention methods for approve, deny, retry, and cancel using plan and run identifiers.
- [x] 2.6 Implement status read models for recent plans, recent runs, pending actions, plan details, and run details.

## 3. Workflow Commands

- [x] 3.1 Implement `deeptasks plan "<goal>"` with default human output and optional JSON output.
- [x] 3.2 Implement `deeptasks do "<goal>"` with dry-run, explicit execution, and approval-boundary behavior.
- [x] 3.3 Implement `deeptasks continue <run-id>` and `deeptasks continue --latest`.
- [x] 3.4 Implement `deeptasks status` with default recent plan, run, and action summaries.
- [x] 3.5 Implement `deeptasks status <id>`, `--plans`, `--runs`, `--actions`, and `--latest` filters.
- [x] 3.6 Implement `deeptasks approve`, `deeptasks deny`, `deeptasks retry`, and `deeptasks cancel`.

## 4. Runtime Configuration Commands

- [x] 4.1 Implement `deeptasks config check` for database availability, provider defaults, API key availability, and tool/MCP/skill summaries.
- [x] 4.2 Implement provider configuration commands needed for common setup without storing plaintext secrets.
- [x] 4.3 Add concise errors and recommended next commands for missing provider defaults, missing API keys, unavailable records, and invalid lifecycle states.

## 5. API Alignment

- [x] 5.1 Identify HTTP routes that can safely delegate to the new application service layer without changing API response contracts.
- [x] 5.2 Refactor matching route behavior to use shared application services or document why a route keeps the existing core-service path.
- [x] 5.3 Add adapter-level tests proving CLI and HTTP paths preserve equivalent behavior for shared user actions where feasible.

## 6. Documentation and Verification

- [x] 6.1 Update README usage examples to show `deeptasks serve`, `deeptasks plan`, `deeptasks do`, `deeptasks status`, and intervention commands.
- [x] 6.2 Add CLI tests with temporary SQLite databases and mocked model providers for plan, do, continue, status, and intervention flows.
- [x] 6.3 Add tests for JSON output shape, human-readable output smoke checks, and exit codes.
- [x] 6.4 Run formatting, type checking, and the relevant unit/API test suites.
- [x] 6.5 Run `gitnexus_detect_changes()` before any commit to verify affected symbols and flows match the intended CLI/service scope.
