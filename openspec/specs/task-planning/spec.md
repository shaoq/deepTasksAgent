## ADDED Requirements

### Requirement: Information-preserving decomposition
The system SHALL generate task DAGs that preserve the user's underlying intent, conversation context, constraints, data, examples, paths, formulas, assumptions, corrections, and expected deliverables without lossy summarization.

#### Scenario: User request contains specific constraints
- **WHEN** a taskable request includes explicit constraints, examples, file paths, formulas, data values, or expected output details
- **THEN** the generated plan SHALL preserve those details in task inputs, descriptions, expected outputs, or acceptance criteria

#### Scenario: User corrects earlier context
- **WHEN** the planning request includes prior conversation context and a later user correction or narrowed scope
- **THEN** the generated plan SHALL reflect the latest correction and SHALL NOT rely on the superseded assumption

### Requirement: Minimum necessary task decomposition
The system SHALL create the fewest task nodes needed to satisfy the inferred intent while preserving dependency boundaries and verifiable acceptance criteria.

#### Scenario: Request can be completed by one executor
- **WHEN** a request can be completed as one coherent task without losing verifiability
- **THEN** the generated plan SHALL contain a single task node with no artificial dependencies

#### Scenario: Request requires distinct phases
- **WHEN** a request requires distinct phases with different inputs, outputs, risks, or executor capabilities
- **THEN** the generated plan SHALL split those phases into separate dependency-linked task nodes

### Requirement: Executor-aware planning
The system SHALL select executor hints from currently available executor types and capability tags while keeping the generated plan independent of any chat2graph-specific expert model.

#### Scenario: Complex task needs agentic execution
- **WHEN** a task requires iterative tool use, file context, skills, or subagent delegation
- **THEN** the generated task node SHALL include a Deep Agents-compatible executor hint and explain the capability reason

#### Scenario: chat2graph expert concepts are not used
- **WHEN** the planner generates task nodes
- **THEN** the plan SHALL use DeepTasks executor hints and SHALL NOT require chat2graph `assigned_expert` fields or chat2graph runtime objects

### Requirement: Local task re-decomposition
The system SHALL support re-decomposing an individual failed task node into a replacement subgraph using the original task, upstream context, failed result, evaluator lesson, and bounded re-decomposition cycle count.

#### Scenario: Task is too complicated
- **WHEN** the evaluator routes a step as `JOB_TOO_COMPLICATED_ERROR` and re-decomposition cycles remain
- **THEN** the planner SHALL generate a smaller replacement DAG for that task without replanning the entire original user request

#### Scenario: Replacement DAG is invalid
- **WHEN** local re-decomposition produces cyclic dependencies or invalid task references
- **THEN** the system SHALL reject the replacement DAG and preserve the previous persisted plan state
