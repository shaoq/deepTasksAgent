## MODIFIED Requirements

### Requirement: Progress view
The system SHALL expose a progress view containing run status, completed steps, total steps, current running or paused steps, progress ratio, latest event, and blocked or approval reason when present.

#### Scenario: Run progress is requested
- **WHEN** the user requests progress for a run
- **THEN** the system SHALL return summarized progress derived from the run state, its task steps, and its events

#### Scenario: Run is paused for approval
- **WHEN** a run is paused because a step requires approval
- **THEN** the progress view SHALL include the paused step and approval reason

### Requirement: Task and run listing
The system SHALL expose APIs to list tasks, plans, runs, task steps, and their current statuses.

#### Scenario: User lists active runs
- **WHEN** the user requests active runs
- **THEN** the system SHALL return plan-level runs that are queued, running, or paused with summarized progress
