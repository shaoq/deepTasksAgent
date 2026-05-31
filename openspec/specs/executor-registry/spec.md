## Purpose

Define how DeepTasks registers, describes, filters, and checks execution backends before they are used by planning or execution.

## Requirements

### Requirement: Executor registry
The system SHALL maintain a registry of configured executors with type, name, enabled status, capability tags, permission requirements, and validation status.

#### Scenario: Planner lists available executors
- **WHEN** a planner requests available executors for a task type
- **THEN** the registry SHALL return enabled executors with matching capabilities and their permission requirements

### Requirement: Tool and MCP configuration
The system SHALL allow local configuration of tools and MCP servers with command, arguments, environment references, enabled status, capability tags, and permission requirements.

#### Scenario: MCP server is configured
- **WHEN** the user adds an MCP server configuration
- **THEN** the system SHALL store the command and secret references without starting the server automatically

### Requirement: Policy-aware executor lookup
The system SHALL evaluate execution policy requirements before an executor is used for a task.

#### Scenario: Executor requires approval
- **WHEN** an executor requires filesystem write permission and policy requires approval for filesystem writes
- **THEN** the registry SHALL indicate that approval is required before the executor can run

### Requirement: LLM executor registration
The system SHALL expose an LLM executor backed by configured model providers.

#### Scenario: LLM executor is requested
- **WHEN** a task requires a generic language-model executor
- **THEN** the registry SHALL provide an executor that obtains its model through the model provider factory
