## MODIFIED Requirements

### Requirement: Core persistence
The system SHALL persist plans, task nodes, task dependency edges, runs, run steps, events, facts, artifacts, model configuration records, tool configuration records, MCP server records, and skill records in local SQLite storage.

#### Scenario: Plan contract is recorded
- **WHEN** a generated plan is persisted
- **THEN** the stored records SHALL retain plan metadata, task node fields, and dependency edges needed by later execution and evaluation

#### Scenario: Run event is recorded
- **WHEN** a task run emits a progress, approval, completion, failure, or cancellation event
- **THEN** the event SHALL be stored with timestamp, run identifier, event type, and structured payload
