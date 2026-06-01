## Context

DeepTasks already has a service-oriented foundation for intent analysis, task DAG planning, executor registry, plan-level runs, DAG scheduling, policy-aware execution, and completion evaluation. The current Deep Agent adapter, however, is only DeepAgent-compatible in shape: it performs a single model-provider chat call and does not yet use LangChain Deep Agents' agent loop, tool calling, filesystem, skills, subagents, or HITL capabilities.

The chat2graph reference project provides useful reasoning-control ideas: information-preserving job decomposition, dependency-aware job graph execution, four-state workflow evaluation, lessons, retries, input backtracking, and re-decomposition when work is too complex. Its runtime should not be imported because it brings a separate AgenticService/Leader/Expert/Reasoner/Workflow/DAL stack that overlaps with DeepTasks and introduces integration risk.

This change therefore keeps DeepTasks as the product orchestration system, adds LangChain Deep Agents as the complex-step execution harness, and self-implements the chat2graph-inspired reasoning-control behavior inside the existing DeepTasks service boundaries.

## Goals / Non-Goals

**Goals:**

- Invoke the real LangChain Deep Agents harness from the DeepTasks deep-agent executor path.
- Preserve DeepTasks' existing service boundaries for planning, execution, orchestration, policy, approval, persistence, and evaluation.
- Improve task decomposition quality by retaining original intent, conversation context, constraints, inputs, outputs, acceptance criteria, and executor hints.
- Add step-level four-state reasoning evaluation:
  - `SUCCESS`
  - `EXECUTION_ERROR`
  - `INPUT_DATA_ERROR`
  - `JOB_TOO_COMPLICATED_ERROR`
- Route evaluated steps through bounded recovery actions: continue, retry, input backtrack, or local re-decomposition.
- Persist enough evaluation and recovery metadata to make runs observable and debuggable.

**Non-Goals:**

- Do not import or depend on chat2graph runtime packages.
- Do not migrate chat2graph's AgenticService, Leader, Expert, Reasoner, Operator, Workflow, DAL, memory, or toolkit graph code.
- Do not add Thinker/Actor dual-model reasoning in this change.
- Do not implement DIKW memory, automatic workflow generation, or toolkit graph recommendation from chat2graph.
- Do not replace DeepTasks' existing plan/run/executor/evaluation APIs with chat2graph APIs.
- Do not require a distributed queue or remote worker runtime.

## Decisions

### Decision 1: DeepTasks remains the orchestration authority

DeepTasks owns plan creation, run creation, step persistence, dependency scheduling, approval state, retries, evaluation, and terminal run status. Deep Agents is invoked only through an executor adapter for a single complex step.

Alternative considered: make Deep Agents the top-level orchestrator and delegate planning/evaluation to it. This would duplicate DeepTasks' plan/run state and make policy, persistence, and approval harder to reason about.

### Decision 2: chat2graph is a reference, not a dependency

The implementation will borrow chat2graph's reasoning concepts but express them in DeepTasks schemas and services. The system will not import chat2graph modules, load chat2graph configs, or depend on chat2graph data models.

Alternative considered: vendor or adapt chat2graph modules. This was rejected because the referenced project carries conflicting runtime assumptions, separate persistence models, and optional dependencies that do not match DeepTasks.

### Decision 3: Use LangChain Deep Agents for complex-step execution

`DeepAgentAdapter` should construct a `create_deep_agent(...)` runnable with:

- model resolved from DeepTasks model-provider configuration;
- tools converted from registered tools and MCP server capabilities;
- skills resolved from DeepTasks skill registry;
- filesystem and shell permissions mapped from `ExecutionPolicy`;
- optional HITL interruption configured for approval-gated operations;
- task context, upstream step evidence, expected outputs, acceptance criteria, and prior lessons.

The adapter still returns `ExecutorResult` so callers do not need to know whether a step used Deep Agents, LLM-only execution, a tool, MCP, or a skill.

Alternative considered: implement a custom ReAct loop directly in DeepTasks. This duplicates a large part of Deep Agents and loses its built-in middleware, state, filesystem, subagent, and HITL support.

### Decision 4: Improve planning through schema-compatible decomposition

Planning will keep the existing `GeneratedPlan` and `TaskNode` contract. The planner prompt and parser should be upgraded to require information-preserving decomposition:

- infer the user's underlying intent before splitting tasks;
- keep constraints, examples, paths, formulas, data, assumptions, and user corrections intact;
- produce the minimum necessary task DAG;
- include self-contained task inputs and acceptance criteria;
- choose executor hints from available executors and capabilities.

Alternative considered: adopt chat2graph's `<decomposition>` output and `assigned_expert` field. This would add a second plan schema and force translation back into DeepTasks models.

### Decision 5: Add step-level reasoning evaluation before final run evaluation

Completion evaluation currently focuses on final run quality. This change adds a step-level evaluator that compares task goal, inputs, upstream evidence, output, artifacts, facts, tool errors, and acceptance criteria. It returns:

- `workflow_status`;
- `evaluation`;
- `lesson`;
- `recommended_action`;
- optional `affected_step_ids`;
- confidence and evidence references.

The four-state priority is:

`EXECUTION_ERROR > INPUT_DATA_ERROR > JOB_TOO_COMPLICATED_ERROR > SUCCESS`

Alternative considered: use only executor success/failure. This cannot distinguish transient execution failures, bad upstream input, and over-large task decomposition.

### Decision 6: Recovery routing is bounded and explicit

The orchestrator will consume evaluator recommendations as follows:

- `SUCCESS`: mark step completed and continue DAG scheduling.
- `EXECUTION_ERROR`: retry the same step with the evaluator lesson until `max_retries` is exhausted.
- `INPUT_DATA_ERROR`: reset selected upstream predecessor steps plus the current step once, inject the lesson into rerun context, then downgrade repeated input errors to execution failure.
- `JOB_TOO_COMPLICATED_ERROR`: locally re-decompose the current task into smaller replacement tasks until `max_redecompose_cycles` is exhausted.

All recovery actions must emit events and persist attempt/recovery metadata.

Alternative considered: let the evaluator directly mutate plans/runs. This hides control flow and makes recovery hard to audit.

### Decision 7: Local re-decomposition replaces a task subgraph, not the whole plan

When a task is too complex, the planner should receive the original task, upstream context, failed output, evaluator lesson, and cycle count, then return a smaller DAG that replaces the current task node while preserving external dependencies:

- predecessor tasks become predecessors of the new subgraph head nodes;
- successor tasks depend on the new subgraph tail nodes;
- old task lineage is preserved for audit.

Alternative considered: restart planning from the original user input. This discards useful completed work and increases cost.

### Decision 8: Store recovery state in durable records

The implementation should persist enough metadata to resume or inspect a run:

- step attempt count;
- evaluator status and lesson;
- recovery action selected;
- backtrack cycle count;
- re-decomposition cycle count;
- task lineage for replaced nodes;
- event records for each decision.

Where possible, use existing JSON metadata columns before adding migrations. Add explicit columns only if queryability or integrity requires them.

## Risks / Trade-offs

- Deep Agents dependency surface increases runtime complexity -> isolate it behind `DeepAgentAdapter` and keep `ExecutorResult` as the stable boundary.
- Tool and filesystem access can create side effects -> map registry permissions and `ExecutionPolicy` into Deep Agents permissions/HITL configuration before invocation.
- Four-state evaluation can misclassify failures -> require priority-ordered evaluation prompts, persist evidence, and keep conservative retry limits.
- Recovery loops can become expensive or infinite -> enforce `max_retries`, `max_input_backtracks`, task timeout, and `max_redecompose_cycles`.
- Local re-decomposition can break DAG invariants -> validate replacement DAGs with the existing DAG validation logic before persisting changes.
- Deep Agents model compatibility depends on tool-calling support -> executor availability should report unsupported or degraded configuration before invocation.
- Structured output support differs by provider -> prefer provider/tool structured output when available and retain validated JSON fallback with conservative failure behavior.

## Migration Plan

1. Add dependency and adapter wiring behind the existing deep-agent executor type.
2. Keep existing one-shot model behavior as a fallback or feature-flagged compatibility path until Deep Agents invocation is verified.
3. Add step-level evaluator data models and service behavior without changing existing final run evaluation behavior.
4. Add recovery routing in orchestration behind bounded configuration defaults.
5. Extend planning prompt and local re-decomposition path while preserving existing `GeneratedPlan` and `TaskNode` contracts.
6. Add tests around adapter construction, evaluator routing, retry limits, backtracking, re-decomposition, and policy-gated Deep Agents tools.

Rollback strategy: disable the Deep Agents executor path and recovery router through configuration, leaving existing LLM/tool/skill execution and final run evaluation behavior intact.

## Open Questions

- Which LangChain model adapter should be the first supported bridge from DeepTasks provider configuration to `BaseChatModel`: OpenAI-compatible only, Anthropic only, or both?
- Should step-level evaluation run after every executor type or only after `deep_agent` and `llm` executors initially?
- Should local re-decomposition be automatic by default or require approval when it changes the persisted task graph?
- Should evaluator results be stored in a dedicated table immediately, or embedded in step output metadata for the first implementation?
