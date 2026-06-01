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
