## Purpose

Define management APIs and result views for inspecting tasks, plans, runs, steps, progress, facts, artifacts, evaluations, and final summaries.

## Requirements

### Requirement: Task and run listing
The system SHALL expose APIs to list tasks, plans, runs, task steps, and their current statuses.

#### Scenario: User lists active runs
- **WHEN** the user requests active runs
- **THEN** the system SHALL return plan-level runs that are queued, running, or paused with summarized progress

### Requirement: Progress view
The system SHALL expose a progress view containing run status, completed steps, total steps, current running or paused steps, progress ratio, latest event, and blocked or approval reason when present.

#### Scenario: Run progress is requested
- **WHEN** the user requests progress for a run
- **THEN** the system SHALL return summarized progress derived from the run state, its task steps, and its events

#### Scenario: Run is paused for approval
- **WHEN** a run is paused because a step requires approval
- **THEN** the progress view SHALL include the paused step and approval reason

### Requirement: Fact and artifact retrieval
The system SHALL expose APIs to retrieve facts and artifacts produced by task execution.

#### Scenario: Artifact metadata is requested
- **WHEN** the user requests artifacts for a run
- **THEN** the system SHALL return artifact metadata and references linked to the producing task step

### Requirement: Result summary
The system SHALL expose a final result summary for completed, failed, cancelled, or reviewed runs.

#### Scenario: Completed run summary is requested
- **WHEN** the user requests the result summary for a completed run
- **THEN** the system SHALL return final status, produced artifacts, key facts, evaluation recommendation, and remaining risks
