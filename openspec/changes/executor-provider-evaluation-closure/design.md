## Context

The current implementation exposes many concepts from the proposals, but some remain loosely connected. The model factory receives a role but selects the first enabled provider. Tool and MCP adapters report not implemented. Skill records are discoverable but not clearly consumed by execution. Evaluation exists but its evidence quality depends on execution result persistence.

## Goals / Non-Goals

**Goals:**
- Make provider role selection deterministic and configurable.
- Ensure executor metadata accurately reflects executable capability.
- Persist executor outputs into step, fact, artifact, and event records.
- Provide skill instructions to LLM or DeepAgent execution when a step selects a skill.
- Make evaluation consume durable execution evidence rather than inferred placeholders.
- Separate provider configuration, provider runtime factories, executor registry, executor adapters, skill parsing, and evaluation into clearer internal modules.

**Non-Goals:**
- Do not build a public skill marketplace.
- Do not implement every MCP protocol feature if MVP scope only supports configuration and lazy startup.
- Do not add cost-based model routing.
- Do not perform an unrelated package-wide rename or remove the `src/deeptasks` package root.

## Decisions

- Add `provider_role_assignments` with one default provider per role. If no assignment exists, fallback to the first enabled provider for backward compatibility.
- Treat executors as having a `validation_status` and an `execution_status`: configured, executable, blocked, or unsupported.
- Keep local tool execution conservative by requiring configured command metadata and policy approval before invocation.
- Keep MCP lazy startup; if protocol execution is not implemented, expose it as configured but unsupported for execution rather than returning a surprising runtime failure.
- Add a skill execution path that injects selected skill instructions into LLM or DeepAgent context.
- Persist normalized executor results before evaluation runs, including structured output, error details, facts, artifacts, and confidence.
- Split executor adapters by backend responsibility, for example `execution/adapters/llm.py`, `execution/adapters/deep_agent.py`, `execution/adapters/tool.py`, `execution/adapters/mcp.py`, and `execution/adapters/skill.py`, or equivalent modules under the existing package.
- Keep provider CRUD and role-default management separate from runtime model construction. Provider service owns stored configuration; provider factory owns adapter construction.
- Keep skill file parsing separate from skill runtime context assembly so discovery errors and execution-time missing-skill errors stay distinct.
- Move evaluation persistence and evidence collection behind evaluation-focused repository or service helpers instead of querying scattered tables directly from routers.

## Risks / Trade-offs

- Implementing unrestricted local tools is risky -> require policy checks and approval gates before shell/filesystem/network operations.
- Role defaults introduce configuration failure modes -> validate that assigned providers exist, are enabled, and have resolvable secrets.
- MCP support may remain partial -> make unsupported execution explicit in metadata and API responses.
- Evaluation can become subjective with model review -> keep deterministic scores and evidence visible as the primary signal.

## Migration Plan

- Add provider role assignment storage and APIs.
- Update model factory to honor role assignments.
- Update executor registry and adapters to report honest executable status.
- Persist normalized execution results from successful and failed steps.
- Update evaluation queries to use persisted step outputs, facts, artifacts, and acceptance criteria.
- Move modules incrementally as behavior changes; avoid a standalone broad refactor unless imports become the primary blocker.
