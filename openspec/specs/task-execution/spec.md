## Purpose

Define how DeepTasks invokes executors under policy controls and persists normalized execution results, facts, artifacts, and failures.

## Requirements

### Requirement: Policy-aware execution
The system SHALL enforce execution policy before invoking any executor that performs shell, filesystem, network, external write, or destructive operations.

#### Scenario: Execution pauses for approval
- **WHEN** a task step requires an operation that policy marks as approval-gated
- **THEN** the run and step SHALL enter a paused approval state and SHALL NOT invoke the executor until approval is recorded

#### Scenario: Approval is granted
- **WHEN** approval is recorded for a paused task step
- **THEN** the system SHALL resume the step and invoke the selected executor

### Requirement: Executor invocation
The system SHALL execute task steps through registered executable adapters using a common execution result contract and SHALL reject configured-but-unsupported executors before invocation.

#### Scenario: Executor returns artifacts
- **WHEN** an executor completes a task and returns artifacts or facts
- **THEN** the system SHALL persist the returned artifacts and facts with links to the run and task step

#### Scenario: Executor is unsupported
- **WHEN** a task selects an executor that is configured but not executable in the current runtime
- **THEN** the system SHALL mark the step failed or blocked with a clear unsupported-executor reason

### Requirement: Execution result normalization
The system SHALL normalize executor outputs into status, structured output, artifacts, facts, logs, suggestions, confidence, and error details.

#### Scenario: Executor fails
- **WHEN** an executor returns or raises a failure
- **THEN** the system SHALL store the failure status, error detail, and event log entry without losing prior run state

#### Scenario: Executor succeeds with structured evidence
- **WHEN** an executor returns output, facts, artifacts, confidence, or logs
- **THEN** the system SHALL persist each supported evidence item in the appropriate run, step, fact, artifact, or event record

### Requirement: Deep Agents executor
The system SHALL provide a Deep Agents-backed or DeepAgent-compatible executor for complex task nodes that need planning, file context, tools, skills, or subagent delegation.

#### Scenario: Complex task uses Deep Agents
- **WHEN** a task node is assigned to the Deep Agents executor
- **THEN** the system SHALL construct the execution context with configured model, tools, skills, permissions, and task context
