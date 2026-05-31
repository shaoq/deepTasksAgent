## Purpose

Define how DeepTasks classifies user input into structured intent, confidence, risk, and next-action recommendations.

## Requirements

### Requirement: Structured intent analysis
The system SHALL analyze user input into a structured intent result containing category, goal, confidence, constraints, expected outputs, missing information, risk level, and recommended next action.

#### Scenario: Taskable input is detected
- **WHEN** the user provides a clear request that can be decomposed into executable work
- **THEN** the system SHALL classify the input as taskable and include a confidence score and normalized goal

### Requirement: Confidence-based behavior
The system SHALL use configurable confidence thresholds to decide whether to ask for clarification, create a draft plan, create a formal plan, or mark the plan as execution-ready.

#### Scenario: Ambiguous input requires clarification
- **WHEN** the intent confidence is below the clarification threshold
- **THEN** the system SHALL return clarification questions and SHALL NOT create an executable plan

### Requirement: Risk detection
The system SHALL detect risk indicators such as filesystem writes, shell execution, external writes, destructive operations, and unclear scope.

#### Scenario: Risky task is identified
- **WHEN** the user input implies destructive or external side effects
- **THEN** the intent result SHALL include elevated risk metadata for later policy checks
