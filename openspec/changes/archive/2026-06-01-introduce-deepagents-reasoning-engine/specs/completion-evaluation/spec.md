## ADDED Requirements

### Requirement: Step-level reasoning evaluation
The system SHALL evaluate individual step execution results against the task goal, inputs, upstream evidence, expected outputs, acceptance criteria, artifacts, facts, tool errors, and executor metadata.

#### Scenario: Step finishes execution
- **WHEN** an executor returns a result for a task step
- **THEN** the system SHALL produce or record a step-level evaluation before routing the step to terminal success, retry, backtrack, or re-decomposition

#### Scenario: Evaluation is disabled
- **WHEN** step-level evaluation is disabled by configuration
- **THEN** the system SHALL route the step using the executor success flag and SHALL record that evaluator routing was skipped

### Requirement: Four-state workflow status
The system SHALL classify evaluated step results into exactly one workflow status: `SUCCESS`, `EXECUTION_ERROR`, `INPUT_DATA_ERROR`, or `JOB_TOO_COMPLICATED_ERROR`.

#### Scenario: Multiple error patterns are present
- **WHEN** an evaluation detects multiple possible status categories
- **THEN** the evaluator SHALL apply the priority order `EXECUTION_ERROR`, `INPUT_DATA_ERROR`, `JOB_TOO_COMPLICATED_ERROR`, then `SUCCESS`

#### Scenario: Input data is intentionally absent
- **WHEN** a step is designed to run without upstream input information
- **THEN** the evaluator SHALL NOT classify the result as `INPUT_DATA_ERROR` solely because upstream input is empty

### Requirement: Evaluation lesson and routing recommendation
The system SHALL produce a lesson and routing recommendation for every evaluated non-success step so orchestration can retry, backtrack, re-decompose, or fail with explicit reasoning.

#### Scenario: Execution error is detected
- **WHEN** the evaluator returns `EXECUTION_ERROR`
- **THEN** the evaluation SHALL include a lesson suitable for retrying the current step or explaining final failure

#### Scenario: Input data error is detected
- **WHEN** the evaluator returns `INPUT_DATA_ERROR`
- **THEN** the evaluation SHALL identify the input evidence or upstream step information that should be reconsidered when available

#### Scenario: Job is too complicated
- **WHEN** the evaluator returns `JOB_TOO_COMPLICATED_ERROR`
- **THEN** the evaluation SHALL include a lesson describing how the task should be decomposed into smaller work

### Requirement: Step evaluation persistence
The system SHALL persist step-level evaluation status, evaluation text, lesson, routing recommendation, confidence, and evidence references linked to the run and step.

#### Scenario: User inspects a run
- **WHEN** the user retrieves run details or run events after an evaluated step
- **THEN** the system SHALL expose the evaluation status, lesson, and selected routing action for that step
