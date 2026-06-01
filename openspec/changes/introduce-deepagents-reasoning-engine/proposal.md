## Why

DeepTasks already has task planning, executor registration, run orchestration, and completion evaluation foundations, but complex task execution is still effectively a single model call and lacks robust reasoning-time recovery. We need to formally introduce LangChain Deep Agents as the complex-step execution harness while self-implementing the chat2graph-inspired decomposition, evaluation, retry, backtracking, and re-decomposition control logic inside DeepTasks.

## What Changes

- Replace the current DeepAgent-compatible one-shot execution behavior with a real LangChain Deep Agents-backed executor path for complex task nodes.
- Enhance planning so generated task DAGs preserve user intent, conversation context, constraints, inputs, expected outputs, and executor hints with higher fidelity.
- Add step-level reasoning evaluation using a four-state workflow status model: `SUCCESS`, `EXECUTION_ERROR`, `INPUT_DATA_ERROR`, and `JOB_TOO_COMPLICATED_ERROR`.
- Add automated recovery routing after evaluation:
  - retry the current step for execution errors within attempt limits;
  - backtrack upstream inputs for input-data errors within a bounded cycle limit;
  - locally re-decompose overly complex tasks within a bounded cycle limit;
  - continue normal DAG scheduling on success.
- Keep chat2graph as a reference only: no runtime dependency, no code import, no DAL/SDK/Reasoner migration.
- Preserve existing API, persistence, policy, approval, and scheduler boundaries where possible.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `task-execution`: Deep Agents execution must invoke the actual deepagents harness with configured model, tools, skills, MCP-derived tools, permissions, and execution context rather than only issuing a single provider chat request.
- `task-planning`: Planner output requirements must include information-preserving decomposition behavior inspired by chat2graph while retaining DeepTasks' existing `GeneratedPlan` and `TaskNode` contract.
- `completion-evaluation`: Evaluation must support step-level four-state reasoning status, lesson generation, and routing recommendations in addition to final run-level scoring.
- `task-orchestration`: Run orchestration must consume evaluator routing recommendations to retry, backtrack, locally re-decompose, or continue scheduling without duplicating the plan/run lifecycle.

## Impact

- Affected code areas:
  - `src/deeptasks/core/deep_agent_adapter.py`
  - `src/deeptasks/core/execution_service.py`
  - `src/deeptasks/core/planning_service.py`
  - `src/deeptasks/core/evaluation_service.py`
  - `src/deeptasks/core/scheduler.py`
  - `src/deeptasks/core/run_service.py`
  - schemas under `src/deeptasks/schemas/`
  - repositories and database schema if evaluation status, retry metadata, or re-decomposition lineage need persistence
- Dependencies:
  - Add LangChain Deep Agents and required LangChain/LangGraph runtime dependencies.
  - Do not add chat2graph as a dependency.
- API impact:
  - Existing API shapes should remain compatible.
  - Responses may be extended with evaluation status, lesson, attempts, and recovery metadata.
- Operational impact:
  - Deep Agents tool access must remain policy-gated.
  - Retry, backtrack, and re-decomposition must have explicit max limits to prevent infinite loops and uncontrolled cost.
