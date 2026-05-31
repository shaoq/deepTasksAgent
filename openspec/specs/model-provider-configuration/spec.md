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
The system SHALL provide a factory that creates runtime chat model clients from enabled provider configurations.

#### Scenario: Consumer requests default planning model
- **WHEN** a planner requests the default planning model
- **THEN** the factory SHALL return a model instance from the configured provider role without exposing provider-specific implementation details

### Requirement: Provider management API
The system SHALL expose API endpoints to list, create, inspect, update, disable, and validate model provider configurations.

#### Scenario: Provider list masks secrets
- **WHEN** the user lists model provider configurations
- **THEN** the response SHALL include secret environment-variable names but SHALL NOT include plaintext secret values
