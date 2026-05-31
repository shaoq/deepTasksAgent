## Why

Task execution must route work to tools, MCP servers, SKILL.md instructions, LLM calls, or later Deep Agents without hard-coding each executor into business flows. A registry layer gives planning and orchestration a stable catalog of available capabilities and permission needs.

## What Changes

- Add executor registry abstractions for Tool, MCP, Skill, LLM, and future DeepAgent executors.
- Add local configuration records and APIs for tools, MCP servers, and skills.
- Add SKILL.md discovery and parsing for Codex/Claude-style skill directories.
- Add capability metadata, allowed tool declarations, and approval flags for registered skills.
- Add policy checks before executor use, using the foundation execution policy model.

## Capabilities

### New Capabilities
- `executor-registry`: Registry and configuration surface for execution backends, tools, MCP servers, LLM executors, and policy-aware executor lookup.
- `skill-registry`: Codex/Claude-style SKILL.md discovery, metadata extraction, indexing, and runtime instruction loading.

### Modified Capabilities

## Impact

- Depends on `core-service-foundation` for storage, APIs, events, and execution policy.
- Depends on `model-provider-config` for LLM executor model creation.
- Provides executor lookup to `task-orchestration-execution`.

## Dependencies

- `core-service-foundation`
- `model-provider-config`
