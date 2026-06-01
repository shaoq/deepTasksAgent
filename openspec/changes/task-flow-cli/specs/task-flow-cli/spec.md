## ADDED Requirements

### Requirement: Workflow-oriented CLI surface
The system SHALL provide a local `deeptasks` CLI organized around user task workflows rather than one command per HTTP endpoint.

#### Scenario: User views CLI help
- **WHEN** the user requests CLI help
- **THEN** the system SHALL present workflow commands for serving, planning, doing work, continuing work, checking status, approving, denying, retrying, cancelling, and configuring the local runtime

#### Scenario: Node-level API commands are not primary workflow commands
- **WHEN** the CLI presents its top-level command surface
- **THEN** the system SHALL NOT require the user to choose internal nodes such as intent analysis, plan persistence, run creation, or event retrieval as separate primary workflow steps

### Requirement: Task planning command
The system SHALL provide a command that accepts a natural-language goal and creates a persisted plan without executing it by default.

#### Scenario: User plans a task
- **WHEN** the user runs `deeptasks plan` with a non-empty goal
- **THEN** the system SHALL analyze the goal, generate a plan, persist the plan, and display the plan identifier, title, status, risk, task count, and next available actions

#### Scenario: Plan output includes task list
- **WHEN** a plan is created from the CLI
- **THEN** the output SHALL include a concise ordered list of planned tasks with their initial statuses and dependency indicators

#### Scenario: Plan command outputs JSON
- **WHEN** the user runs `deeptasks plan` with JSON output enabled
- **THEN** the system SHALL return machine-readable plan data including plan id, status, risk, tasks, dependencies, and next actions

### Requirement: Task execution command
The system SHALL provide a command that accepts a natural-language goal and can carry the task flow from planning into execution when explicitly requested.

#### Scenario: User creates an execution-ready task flow
- **WHEN** the user runs `deeptasks do` with a goal and explicit execution enabled
- **THEN** the system SHALL analyze the goal, create or reuse an approved plan according to command options, create a run, execute the local scheduling pass, and display the run status summary

#### Scenario: Execution is not implicit when approval is required
- **WHEN** a generated plan or run operation requires approval
- **THEN** the system SHALL stop at the approval boundary and display the pending action needed to continue

#### Scenario: User performs a dry run
- **WHEN** the user runs `deeptasks do` with dry-run behavior enabled
- **THEN** the system SHALL show the planned flow and required actions without creating a run or executing steps

### Requirement: Continue existing work
The system SHALL provide a command for continuing an existing run by identifier or by selecting the latest continuable run.

#### Scenario: Continue a specific run
- **WHEN** the user runs `deeptasks continue <run-id>`
- **THEN** the system SHALL load the run, execute the next local scheduling pass when the run is continuable, and display updated progress

#### Scenario: Continue latest run
- **WHEN** the user runs `deeptasks continue --latest`
- **THEN** the system SHALL select the most recent queued, running, paused, or retryable run and continue or report the required pending action

#### Scenario: No continuable run exists
- **WHEN** the user requests continuation and no matching run can continue
- **THEN** the system SHALL exit with a non-zero status and explain that no continuable run was found

### Requirement: Unified status view
The system SHALL provide a unified status command for recent plans, runs, pending actions, and detailed views for a selected plan or run.

#### Scenario: User views default status
- **WHEN** the user runs `deeptasks status` without filters
- **THEN** the system SHALL display recent plans, recent runs, and pending user actions with concise identifiers, statuses, timestamps, and titles or reasons

#### Scenario: User lists pending actions
- **WHEN** the user runs `deeptasks status --actions`
- **THEN** the system SHALL display pending plan approvals, run approvals, retry decisions, and blocked work with the target id and recommended next command

#### Scenario: User views a plan detail
- **WHEN** the user runs `deeptasks status <plan-id>` for a plan identifier
- **THEN** the system SHALL display plan metadata, approval state, risk, task list, progress, associated runs, and next available actions

#### Scenario: User views a run detail
- **WHEN** the user runs `deeptasks status <run-id>` for a run identifier
- **THEN** the system SHALL display run metadata, step progress, current or blocked step, recent events, failure reason when present, and result summary when available

#### Scenario: User requests JSON status
- **WHEN** the user runs a status command with JSON output enabled
- **THEN** the system SHALL return the same status information in a machine-readable structure

### Requirement: User intervention commands
The system SHALL provide commands for approving, denying, retrying, and cancelling plans or runs using user-facing identifiers.

#### Scenario: User approves pending work
- **WHEN** the user runs `deeptasks approve <id>` for a pending plan or run approval target
- **THEN** the system SHALL apply the approval through the shared service layer and display the updated status and next action

#### Scenario: User denies pending work
- **WHEN** the user runs `deeptasks deny <id>` with a reason
- **THEN** the system SHALL reject the pending plan or run operation, persist the reason when supported, and display the updated terminal or blocked status

#### Scenario: User retries a failed run
- **WHEN** the user runs `deeptasks retry <run-id>` for a retryable failed run
- **THEN** the system SHALL transition the run back to a continuable state and display the retry status

#### Scenario: User cancels a run
- **WHEN** the user runs `deeptasks cancel <run-id>` for a cancellable run
- **THEN** the system SHALL cancel the run and display the cancellation status

### Requirement: Runtime configuration command
The system SHALL provide configuration commands for checking and preparing the local runtime needed by task flows.

#### Scenario: User checks configuration
- **WHEN** the user runs `deeptasks config check`
- **THEN** the system SHALL report database availability, provider default coverage, referenced API key availability, and available tool, MCP, and skill configuration summaries

#### Scenario: User configures provider defaults
- **WHEN** the user configures a provider or provider default through the CLI
- **THEN** the system SHALL persist the configuration through the same provider services used by the API and SHALL NOT store plaintext secret values

### Requirement: Shared application service behavior
The CLI SHALL call shared application services for task-flow behavior instead of duplicating business logic or invoking HTTP routers.

#### Scenario: CLI plans a task through shared services
- **WHEN** the CLI creates a plan
- **THEN** the system SHALL execute the same intent and planning service behavior used by the application layer and persist compatible plan records

#### Scenario: HTTP and CLI share user-action semantics
- **WHEN** an HTTP adapter and a CLI adapter expose the same user action
- **THEN** both adapters SHALL delegate to the same application service behavior or an explicitly equivalent core service path

#### Scenario: CLI runs without HTTP server
- **WHEN** the user runs a local CLI task-flow command while the FastAPI service is not running
- **THEN** the command SHALL be able to operate through local service-layer calls when required local configuration is available

### Requirement: CLI output and exit codes
The system SHALL provide predictable terminal output and exit codes for successful, blocked, invalid, and failed commands.

#### Scenario: Command succeeds
- **WHEN** a CLI command completes successfully
- **THEN** the system SHALL exit with status code 0 and display either human-readable output or JSON according to the selected output mode

#### Scenario: Command is blocked by approval
- **WHEN** a CLI command cannot continue because user approval is required
- **THEN** the system SHALL display the pending approval target and recommended intervention command

#### Scenario: Command input is invalid
- **WHEN** a CLI command receives missing or invalid arguments
- **THEN** the system SHALL exit with a non-zero status and display actionable usage or validation feedback

#### Scenario: Service-layer operation fails
- **WHEN** a service-layer operation fails due to missing provider configuration, missing records, invalid state, or execution error
- **THEN** the CLI SHALL exit with a non-zero status and display a concise error message without exposing plaintext secrets
