## Why

Several runtime capabilities are currently present as metadata or placeholders but are not fully connected: provider role defaults ignore the requested role, tool/MCP/skill execution semantics are unclear, executor results are not consistently persisted, and evaluation cannot reliably consume complete execution evidence.

## What Changes

- Add role-specific provider default assignments for intent, planning, execution, and evaluation.
- Clarify and implement executor capability levels for LLM, DeepAgent, local tool, MCP, and skill-backed execution.
- Persist normalized executor outputs, facts, artifacts, and errors from task steps.
- Ensure skill instructions can be injected into runtime execution context.
- Update evaluation to use stored task criteria, step results, facts, artifacts, and optional model review as the evidence set.

## Capabilities

### New Capabilities

### Modified Capabilities
- `model-provider-configuration`: Add persistent role-specific default provider selection.
- `executor-registry`: Distinguish configured executors from executable adapters and expose accurate validation status.
- `skill-registry`: Make runtime skill instructions available to executors.
- `task-execution`: Persist normalized executor results and evidence.
- `completion-evaluation`: Evaluate from the complete persisted execution evidence set.

## Impact

- Affects provider storage/API, model factory selection, executor adapters, execution service result handling, skill service integration, and evaluation service evidence collection.
- May add provider-default APIs and tests.
- Does not require replacing the existing FastAPI or SQLite foundation.
