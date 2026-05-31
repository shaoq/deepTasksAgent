## Purpose

Define how DeepTasks invokes executors under policy controls and persists normalized execution results, facts, artifacts, and failures.

## Requirements

### Requirement: Policy-aware execution
The system SHALL enforce execution policy before invoking any executor that performs shell, filesystem, network, external write, or destructive operations.

#### Scenario: Execution pauses for approval
- **WHEN** a task node requires an operation that policy marks as approval-gated
- **THEN** the run SHALL enter a paused approval state and SHALL NOT invoke the executor until approval is recorded

### Requirement: Executor invocation
The system SHALL execute task nodes through registered executors using a common execution result contract.

#### Scenario: Executor returns artifacts
- **WHEN** an executor completes a task and returns artifacts or facts
- **THEN** the system SHALL persist the returned artifacts and facts with links to the run and task step

### Requirement: Deep Agents executor
The system SHALL provide a Deep Agents-backed executor for complex task nodes that need planning, file context, tools, skills, or subagent delegation.

#### Scenario: Complex task uses Deep Agents
- **WHEN** a task node is assigned to the Deep Agents executor
- **THEN** the system SHALL construct the agent with configured model, tools, skills, permissions, and task context

### Requirement: Execution result normalization
The system SHALL normalize executor outputs into status, structured output, artifacts, facts, logs, suggestions, and confidence.

#### Scenario: Executor fails
- **WHEN** an executor returns or raises a failure
- **THEN** the system SHALL store the failure status, error detail, and event log entry without losing prior run state
