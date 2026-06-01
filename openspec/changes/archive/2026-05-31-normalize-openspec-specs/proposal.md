## Why

The archived OpenSpec capability files are not valid final specs: `openspec list --specs` reports zero requirements and strict validation fails for every spec. This blocks reliable proposal review, implementation gating, and future archive operations.

## What Changes

- Normalize every active capability spec from change-delta format to final spec format.
- Add required `## Purpose` and `## Requirements` sections to each spec.
- Preserve the existing requirement names, normative text, and scenarios while moving them under the correct final-spec headings.
- Add a lightweight governance capability documenting that active specs must remain strict-validation compatible.
- Do not change application behavior or API contracts in this change.

## Capabilities

### New Capabilities
- `openspec-spec-governance`: Validation and formatting requirements for active OpenSpec capability files.

### Modified Capabilities
- `completion-evaluation`: Normalize spec file structure without changing runtime requirements.
- `executor-registry`: Normalize spec file structure without changing runtime requirements.
- `intent-recognition`: Normalize spec file structure without changing runtime requirements.
- `model-provider-configuration`: Normalize spec file structure without changing runtime requirements.
- `service-foundation`: Normalize spec file structure without changing runtime requirements.
- `skill-registry`: Normalize spec file structure without changing runtime requirements.
- `task-execution`: Normalize spec file structure without changing runtime requirements.
- `task-management`: Normalize spec file structure without changing runtime requirements.
- `task-orchestration`: Normalize spec file structure without changing runtime requirements.
- `task-planning`: Normalize spec file structure without changing runtime requirements.

## Impact

- Affects only OpenSpec documentation under `openspec/specs`.
- No runtime code, database schema, or API behavior changes.
- Enables `openspec validate --all --strict` and makes existing capability requirements visible to OpenSpec tooling.
