## MODIFIED Requirements

### Requirement: Deep Agents executor
The system SHALL provide a LangChain Deep Agents-backed executor for complex task nodes that need planning, file context, tools, skills, MCP-derived tools, or subagent delegation.

#### Scenario: Complex task uses Deep Agents
- **WHEN** a task node is assigned to the Deep Agents executor
- **THEN** the system SHALL construct the Deep Agents harness with the configured execution model, available tools, skills, permissions, and task context

#### Scenario: Deep Agents result is normalized
- **WHEN** the Deep Agents harness returns a final response, structured response, artifacts, facts, tool evidence, or errors
- **THEN** the system SHALL normalize the result into the common executor result contract before persistence

#### Scenario: Deep Agents runtime is unavailable
- **WHEN** the Deep Agents executor is selected but required dependencies or model capabilities are unavailable
- **THEN** the system SHALL fail or block the step with a clear unsupported-runtime reason without attempting unsafe fallback execution

## ADDED Requirements

### Requirement: Deep Agents policy mapping
The system SHALL map DeepTasks execution policy, executor permissions, and approval requirements into Deep Agents tool, filesystem, shell, network, and human-in-the-loop controls before invoking the harness.

#### Scenario: Approval-gated tool is requested
- **WHEN** a Deep Agents task requires a tool or filesystem operation that policy marks as approval-gated
- **THEN** the system SHALL pause or interrupt execution for approval before the operation is performed

#### Scenario: Blocked permission is requested
- **WHEN** a Deep Agents task requires a permission that execution policy blocks
- **THEN** the system SHALL prevent the operation and record a policy-blocked result or event

### Requirement: Deep Agents execution context
The system SHALL provide each Deep Agents step with a self-contained execution context including task description, inputs, upstream evidence, expected outputs, acceptance criteria, available tools, available skills, and prior evaluator lessons.

#### Scenario: Step has upstream dependencies
- **WHEN** a Deep Agents step depends on completed predecessor steps
- **THEN** the executor context SHALL include the predecessor outputs, artifacts, facts, and relevant evaluator lessons

#### Scenario: Step is retried
- **WHEN** a Deep Agents step is retried after evaluator feedback
- **THEN** the executor context SHALL include the prior failure evidence and lesson that caused the retry
