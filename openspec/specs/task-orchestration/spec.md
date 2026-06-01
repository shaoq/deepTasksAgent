## Purpose

Define how DeepTasks creates runs from plans, schedules DAG task execution, emits lifecycle events, and handles cancellation, approval, and retry operations.

## Requirements

### Requirement: Run creation from plan
The system SHALL create one execution run from an approved or execution-ready task plan and SHALL initialize task step records for every task node in the plan.

#### Scenario: Run starts from approved plan
- **WHEN** the user starts a run for an approved plan
- **THEN** the system SHALL create one run linked to the plan, initialize task step records, and begin scheduling ready task nodes

#### Scenario: Plan has multiple task nodes
- **WHEN** an approved plan contains multiple task nodes
- **THEN** the system SHALL create one run with multiple steps instead of creating one run per task node

### Requirement: DAG scheduling
The system SHALL schedule task steps according to dependency edges, step statuses, and configured parallelism limits.

#### Scenario: Dependent task waits
- **WHEN** a task step depends on an incomplete task step
- **THEN** the scheduler SHALL NOT execute the dependent step until all required dependency steps complete successfully

#### Scenario: Independent tasks are ready
- **WHEN** multiple pending task steps have no incomplete dependencies
- **THEN** the scheduler SHALL execute up to the configured parallelism limit

### Requirement: Cancellation and retry
The system SHALL allow local users to cancel running runs and retry failed task steps according to policy.

#### Scenario: Run is cancelled
- **WHEN** the user cancels a running run
- **THEN** the system SHALL stop scheduling new task nodes and mark cancellable active steps as cancelled

#### Scenario: Failed step is retried
- **WHEN** the user retries a failed step
- **THEN** the system SHALL reset the step for another execution attempt without recreating the whole plan

### Requirement: Run lifecycle events
The system SHALL emit events for run start, task start, progress, approval required, task completion, task failure, retry, cancellation, and run completion.

#### Scenario: Task completion event is emitted
- **WHEN** a task node finishes successfully
- **THEN** the system SHALL store a task completion event and update derived run progress

#### Scenario: Run reaches terminal state
- **WHEN** all task steps are terminal
- **THEN** the system SHALL emit a run completion, failure, or cancellation event matching the final run status

### Requirement: Run APIs
The system SHALL expose API endpoints to create runs, inspect run details, stream or poll events, cancel runs, approve paused operations, and retry failed steps.

#### Scenario: Run events are retrieved
- **WHEN** the user requests run events
- **THEN** the system SHALL return ordered events for the requested run
