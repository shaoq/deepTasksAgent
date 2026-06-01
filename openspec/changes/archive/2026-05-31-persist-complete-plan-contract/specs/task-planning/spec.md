## MODIFIED Requirements

### Requirement: Plan persistence
The system SHALL persist generated plans, original user input, intent analysis references, plan assumptions, plan risk metadata, task nodes, dependency edges, executor hints, inputs, expected outputs, acceptance criteria, and approval state.

#### Scenario: Plan is retrieved
- **WHEN** the user requests a stored plan
- **THEN** the system SHALL return the plan metadata, original input, intent analysis, task nodes, dependency edges, status, and approval state

#### Scenario: Rich task node fields are retrieved
- **WHEN** a stored plan contains task nodes with executor hints, inputs, expected outputs, acceptance criteria, and risk metadata
- **THEN** the plan response SHALL include those fields without dropping or replacing them with defaults

### Requirement: Task DAG generation
The system SHALL generate task plans as directed acyclic graphs with task nodes, dependencies, task types, executor hints, inputs, expected outputs, acceptance criteria, and risk metadata.

#### Scenario: Plan dependencies are generated
- **WHEN** a taskable request requires ordered work
- **THEN** the generated plan SHALL include dependencies between task nodes and SHALL reject cycles

#### Scenario: Dependency representations disagree
- **WHEN** a generated plan includes dependency edges that contradict task-node dependency lists
- **THEN** the system SHALL reject the plan instead of persisting an ambiguous DAG
