## Purpose

Define the local FastAPI service foundation, configuration model, persistence primitives, execution policy, and shared lifecycle statuses used by other capabilities.

## Requirements

### Requirement: Local API service foundation
The system SHALL provide a Python FastAPI service that can be started locally and expose health and metadata endpoints.

#### Scenario: Health check succeeds
- **WHEN** the local service is running
- **THEN** a health endpoint SHALL return a successful response with service status information

### Requirement: Configuration loading
The system SHALL load application configuration from local config files and environment variables, and SHALL reference secrets through environment variable names instead of storing plaintext secret values.

#### Scenario: Secret reference is loaded
- **WHEN** a model or tool configuration references an environment variable for a secret
- **THEN** the system SHALL resolve the secret at runtime without persisting the plaintext value

### Requirement: Core persistence
The system SHALL persist plans, task nodes, task dependency edges, runs, run steps, events, facts, artifacts, model configuration records, tool configuration records, MCP server records, and skill records in local SQLite storage.

#### Scenario: Plan contract is recorded
- **WHEN** a generated plan is persisted
- **THEN** the stored records SHALL retain plan metadata, task node fields, and dependency edges needed by later execution and evaluation

#### Scenario: Run event is recorded
- **WHEN** a task run emits a progress, approval, completion, failure, or cancellation event
- **THEN** the event SHALL be stored with timestamp, run identifier, event type, and structured payload

### Requirement: Shared execution policy
The system SHALL expose a local execution policy model covering shell access, filesystem read and write, network access, external write operations, approval requirements, timeout limits, step limits, and budget limits.

#### Scenario: Risky operation requires approval
- **WHEN** a later executor requests an operation that matches a configured approval category
- **THEN** the policy model SHALL represent that the operation requires approval before execution continues

### Requirement: Shared domain statuses
The system SHALL define shared statuses for plans, tasks, runs, and task step executions so later modules use consistent lifecycle values.

#### Scenario: Status values are reused
- **WHEN** a later module creates or updates a plan, task, run, or step
- **THEN** it SHALL use the shared status definitions from the service foundation

### Requirement: Local startup script
The system SHALL provide a project-level startup script for running the local FastAPI service.

#### Scenario: Service starts from the script
- **WHEN** a developer runs the project startup script from the repository
- **THEN** the script SHALL start the local FastAPI service using the configured host and port

#### Scenario: Startup summary is printed
- **WHEN** the startup script begins launching the service
- **THEN** it SHALL print the effective service address and debug mode before handing control to the service process

### Requirement: Configuration-driven service startup
The system SHALL use application settings when starting the local service instead of hard-coded runtime values.

#### Scenario: Host and port come from configuration
- **WHEN** `DEEPTASKS_HOST` or `DEEPTASKS_PORT` are set
- **THEN** the service startup SHALL bind Uvicorn to the configured host and port

#### Scenario: Debug mode controls development behavior
- **WHEN** debug mode is enabled in application settings
- **THEN** the service startup SHALL enable development-oriented logging and reload behavior

### Requirement: Startup and lifecycle logging
The system SHALL initialize consistent application logging during service startup and emit lifecycle diagnostics for local troubleshooting.

#### Scenario: Logging is configured before startup
- **WHEN** the service entrypoint starts
- **THEN** application logs SHALL include timestamp, severity, logger name, and message fields

#### Scenario: Startup lifecycle is logged
- **WHEN** the application lifecycle initializes persistence
- **THEN** the system SHALL log startup begin and successful persistence initialization

#### Scenario: Startup failure includes exception context
- **WHEN** application startup fails during lifecycle initialization
- **THEN** the system SHALL log the failure with exception context before the startup error propagates

#### Scenario: Shutdown lifecycle is logged
- **WHEN** the service shuts down
- **THEN** the system SHALL log application shutdown and persistence closure
