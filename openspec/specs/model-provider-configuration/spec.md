## Purpose

Define how DeepTasks stores model provider configuration, validates secret references, and constructs runtime model clients without exposing plaintext secrets.

## Requirements

### Requirement: Provider records
The system SHALL allow a local user to configure OpenAI-compatible and Anthropic model providers with name, provider type, default model, API key environment variable, optional base URL, timeout, retry, and enabled status.

#### Scenario: OpenAI-compatible provider is stored
- **WHEN** the user creates an OpenAI-compatible provider with a base URL, model, and API key environment variable
- **THEN** the system SHALL store the provider configuration without storing the plaintext API key

### Requirement: Provider validation
The system SHALL validate provider configuration structure and SHALL expose an explicit operation to validate runtime connectivity.

#### Scenario: Missing secret is reported
- **WHEN** a provider validation request references an API key environment variable that is not set
- **THEN** the system SHALL return a validation failure explaining that the secret reference cannot be resolved

### Requirement: Runtime model factory
The system SHALL provide a factory that creates runtime chat model clients from enabled provider configurations and SHALL honor role-specific default provider assignments for intent, planning, execution, and evaluation.

#### Scenario: Consumer requests default planning model
- **WHEN** a planner requests the default planning model
- **THEN** the factory SHALL return a model instance from the configured planning provider role without exposing provider-specific implementation details

#### Scenario: Role default is not configured
- **WHEN** a consumer requests a default model for a role with no explicit assignment
- **THEN** the factory SHALL use a documented fallback provider selection rule

#### Scenario: Assigned role provider is disabled
- **WHEN** a consumer requests a default model for a role assigned to a disabled provider
- **THEN** the factory SHALL return a clear configuration error

### Requirement: Provider management API
The system SHALL expose API endpoints to list, create, inspect, update, disable, validate, and assign role defaults for model provider configurations.

#### Scenario: Provider list masks secrets
- **WHEN** the user lists model provider configurations
- **THEN** the response SHALL include secret environment-variable names but SHALL NOT include plaintext secret values

#### Scenario: Role default is assigned
- **WHEN** the user assigns a provider as the default for a role
- **THEN** the system SHALL persist the assignment and use it for future default model requests for that role
