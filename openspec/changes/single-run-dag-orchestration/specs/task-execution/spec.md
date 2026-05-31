## MODIFIED Requirements

### Requirement: Policy-aware execution
The system SHALL enforce execution policy before invoking any executor that performs shell, filesystem, network, external write, or destructive operations.

#### Scenario: Execution pauses for approval
- **WHEN** a task step requires an operation that policy marks as approval-gated
- **THEN** the run and step SHALL enter a paused approval state and SHALL NOT invoke the executor until approval is recorded

#### Scenario: Approval is granted
- **WHEN** approval is recorded for a paused task step
- **THEN** the system SHALL resume the step and invoke the selected executor

### Requirement: Executor invocation
The system SHALL execute task steps through registered executors using a common execution result contract.

#### Scenario: Executor returns artifacts
- **WHEN** an executor completes a task and returns artifacts or facts
- **THEN** the system SHALL persist the returned artifacts and facts with links to the run and task step

#### Scenario: Executor returns success
- **WHEN** an executor returns a successful result
- **THEN** the system SHALL mark the step completed and record normalized output

### Requirement: Execution result normalization
The system SHALL normalize executor outputs into status, structured output, artifacts, facts, logs, suggestions, and confidence.

#### Scenario: Executor fails
- **WHEN** an executor returns or raises a failure
- **THEN** the system SHALL store the failure status, error detail, and event log entry without losing prior run state
