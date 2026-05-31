## Purpose

Define how DeepTasks creates runs from plans, schedules DAG task execution, emits lifecycle events, and handles cancellation, approval, and retry operations.

## Requirements

### Requirement: Run creation from plan
The system SHALL create an execution run from an approved or execution-ready task plan.

#### Scenario: Run starts from approved plan
- **WHEN** the user starts a run for an approved plan
- **THEN** the system SHALL create a run, initialize task step records, and begin scheduling ready task nodes

### Requirement: DAG scheduling
The system SHALL schedule task nodes according to dependencies, task statuses, and configured parallelism limits.

#### Scenario: Dependent task waits
- **WHEN** a task node depends on an incomplete task node
- **THEN** the scheduler SHALL NOT execute the dependent task until all required dependencies complete successfully

### Requirement: Run lifecycle events
The system SHALL emit events for run start, task start, progress, approval required, task completion, task failure, retry, cancellation, and run completion.

#### Scenario: Task completion event is emitted
- **WHEN** a task node finishes successfully
- **THEN** the system SHALL store a task completion event and update derived run progress

### Requirement: Cancellation and retry
The system SHALL allow local users to cancel running runs and retry failed task steps according to policy.

#### Scenario: Run is cancelled
- **WHEN** the user cancels a running run
- **THEN** the system SHALL stop scheduling new task nodes and mark cancellable active steps as cancelled

### Requirement: Run APIs
The system SHALL expose API endpoints to create runs, inspect run details, stream or poll events, cancel runs, approve paused operations, and retry failed steps.

#### Scenario: Run events are retrieved
- **WHEN** the user requests run events
- **THEN** the system SHALL return ordered events for the requested run
