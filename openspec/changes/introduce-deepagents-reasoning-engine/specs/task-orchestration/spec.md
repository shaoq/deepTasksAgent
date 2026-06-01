## ADDED Requirements

### Requirement: Evaluator-driven recovery routing
The system SHALL route completed step executions according to step-level evaluator recommendations while preserving existing run, step, dependency, approval, and event semantics.

#### Scenario: Step evaluates as success
- **WHEN** a step evaluation returns `SUCCESS`
- **THEN** the orchestrator SHALL mark the step completed and continue scheduling dependency-ready steps

#### Scenario: Step evaluates as execution error
- **WHEN** a step evaluation returns `EXECUTION_ERROR` and retry attempts remain
- **THEN** the orchestrator SHALL reset the same step for retry with the evaluator lesson included in the next execution context

#### Scenario: Step evaluates as input data error
- **WHEN** a step evaluation returns `INPUT_DATA_ERROR` and input backtrack cycles remain
- **THEN** the orchestrator SHALL reset the selected upstream predecessor steps and the current step for re-execution with the evaluator lesson included

#### Scenario: Step evaluates as too complicated
- **WHEN** a step evaluation returns `JOB_TOO_COMPLICATED_ERROR` and re-decomposition cycles remain
- **THEN** the orchestrator SHALL request local task re-decomposition and schedule the replacement subgraph after validation

### Requirement: Recovery limits
The system SHALL enforce configured limits for execution retries, input backtracking, re-decomposition cycles, reasoning rounds, and step timeout.

#### Scenario: Retry limit is exhausted
- **WHEN** a step receives `EXECUTION_ERROR` after exhausting retry attempts
- **THEN** the orchestrator SHALL mark the step failed and SHALL NOT retry it again automatically

#### Scenario: Input backtrack limit is exhausted
- **WHEN** a step receives repeated `INPUT_DATA_ERROR` after exhausting backtrack cycles
- **THEN** the orchestrator SHALL stop backtracking and route the current step to failure or execution-error handling

#### Scenario: Re-decomposition limit is exhausted
- **WHEN** a task receives `JOB_TOO_COMPLICATED_ERROR` after exhausting re-decomposition cycles
- **THEN** the orchestrator SHALL mark the task failed with the final evaluator lesson

### Requirement: Recovery observability
The system SHALL emit lifecycle events and persist metadata for every evaluator-driven recovery decision.

#### Scenario: Recovery action is selected
- **WHEN** the orchestrator selects retry, backtrack, re-decomposition, or failure from an evaluation
- **THEN** the system SHALL emit an event containing the workflow status, selected action, lesson, attempt count, and affected step or task identifiers

### Requirement: Replacement subgraph lineage
The system SHALL preserve lineage between a task replaced by local re-decomposition and the generated replacement task nodes.

#### Scenario: Task is replaced
- **WHEN** local re-decomposition replaces a failed task node with a smaller subgraph
- **THEN** the system SHALL retain the original task identifier or lineage metadata so later inspection can explain why replacement occurred
