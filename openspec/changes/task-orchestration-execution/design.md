## Context

Planning creates task DAGs but must not directly execute them. The runtime layer owns the transition from approved plans to runs, including scheduling, executor invocation, event logging, and policy interruptions.

## Goals / Non-Goals

**Goals:**
- Execute stored task DAGs with dependency-aware scheduling.
- Emit observable events and maintain run/step statuses.
- Enforce execution policy and support approval pauses.
- Integrate executor registry results and Deep Agents for complex task execution.
- Provide APIs for starting, inspecting, streaming, cancelling, approving, and retrying runs.

**Non-Goals:**
- Implement completion scoring or final quality evaluation.
- Build a frontend progress dashboard.
- Implement distributed workers in the first version.

## Decisions

- Use a local async orchestration loop for MVP instead of a distributed queue because the product is scoped as a single-user local tool.
- Store every significant state transition as an event so progress and debugging do not depend only on final row state.
- Resolve executor hints at run time through the registry to reflect current configuration.
- Treat approval as a first-class paused state, not an error.
- Wrap Deep Agents behind the same executor result contract used by other executors.

## Risks / Trade-offs

- Long-running tasks can outlive HTTP requests -> use background execution and event polling/SSE endpoints.
- Automatic execution can perform side effects -> enforce policy checks before executor invocation and pause for approval when required.
- Deep Agents can hide internal progress -> capture available streaming/status output into run events when possible.

## Migration Plan

- Implement after planning and registry proposals.
- Start with local background execution and repository-backed state.
- Keep worker abstraction thin so a future queue backend can replace the local loop.
