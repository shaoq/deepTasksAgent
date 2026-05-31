## Purpose

Define how DeepTasks generates, validates, persists, retrieves, and approves structured task DAG plans.

## Requirements

### Requirement: Task DAG generation
The system SHALL generate task plans as directed acyclic graphs with task nodes, dependencies, task types, executor hints, inputs, expected outputs, acceptance criteria, and risk metadata.

#### Scenario: Plan dependencies are generated
- **WHEN** a taskable request requires ordered work
- **THEN** the generated plan SHALL include dependencies between task nodes and SHALL reject cycles

### Requirement: Plan persistence
The system SHALL persist generated plans, original user input, intent analysis references, task nodes, dependency edges, and approval state.

#### Scenario: Plan is retrieved
- **WHEN** the user requests a stored plan
- **THEN** the system SHALL return the plan metadata, task nodes, dependencies, status, and approval state

### Requirement: Plan approval
The system SHALL allow a local user to approve a generated plan before execution when confidence or policy requires approval.

#### Scenario: Plan waits for approval
- **WHEN** a generated plan is not execution-ready due to confidence or policy
- **THEN** the system SHALL keep the plan in a non-running state until approval is recorded

### Requirement: Planner API
The system SHALL expose API endpoints for intent analysis, plan creation, plan retrieval, and plan approval.

#### Scenario: Plan creation from user input
- **WHEN** the user submits taskable input to create a plan
- **THEN** the system SHALL store and return a normalized plan with task nodes and dependency information
