## Purpose

Define the required format and validation expectations for active OpenSpec capability files in this project.

## Requirements

### Requirement: Active specs are strict-validation compatible
The project SHALL keep active OpenSpec capability files in the final spec format accepted by `openspec validate --all --strict`.

#### Scenario: Spec validation is run
- **WHEN** the project validates all OpenSpec files in strict mode
- **THEN** every active spec SHALL pass validation

### Requirement: Active specs expose counted requirements
The project SHALL structure active specs so OpenSpec tooling can discover and count each requirement.

#### Scenario: Spec list is requested
- **WHEN** the project lists specs through OpenSpec tooling
- **THEN** each active capability SHALL report its requirements instead of zero requirements caused by invalid headings

### Requirement: Archived deltas remain separate from active specs
The project SHALL use delta headings such as `ADDED`, `MODIFIED`, `REMOVED`, and `RENAMED` only in change specs, not in active final specs.

#### Scenario: Change is archived
- **WHEN** a change is archived into active specs
- **THEN** the resulting active spec SHALL contain `## Purpose` and `## Requirements` sections
