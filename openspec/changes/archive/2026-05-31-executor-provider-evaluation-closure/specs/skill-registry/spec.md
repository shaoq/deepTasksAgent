## MODIFIED Requirements

### Requirement: Runtime skill instructions
The system SHALL provide normalized skill instructions and metadata to executors when a task selects a skill or requires skill-backed context.

#### Scenario: Skill executor prepares context
- **WHEN** a task is assigned to a registered skill
- **THEN** the executor SHALL receive the skill instructions and metadata needed to perform the task

#### Scenario: Skill is missing
- **WHEN** a task references a skill that is not registered or failed to load
- **THEN** execution SHALL fail or pause with a clear missing-skill reason before invoking the executor

### Requirement: Skill management API
The system SHALL expose API endpoints to list registered skills, inspect skill metadata, reload skills from configured directories, and report runtime availability.

#### Scenario: Skill list includes load errors
- **WHEN** a skill file cannot be parsed cleanly
- **THEN** the skill management API SHALL expose the load error without crashing the service

#### Scenario: Skill runtime availability is requested
- **WHEN** the user inspects a registered skill
- **THEN** the system SHALL indicate whether the skill can be used for execution
