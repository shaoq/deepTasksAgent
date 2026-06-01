## 1. Dependency And Configuration Foundation

- [ ] 1.1 Add LangChain Deep Agents and required LangChain/LangGraph runtime dependencies.
- [ ] 1.2 Add configuration defaults for step evaluation enablement, max retries, max input backtracks, max re-decomposition cycles, max reasoning rounds, and step timeout.
- [ ] 1.3 Add or extend schemas for workflow status, evaluator routing action, evaluator lesson, recovery metadata, and task lineage metadata.
- [ ] 1.4 Decide and implement the initial persistence shape for step-level evaluation and recovery metadata.

## 2. Model And Tool Bridge For Deep Agents

- [ ] 2.1 Implement a bridge from configured DeepTasks model providers to a LangChain-compatible chat model for the first supported providers.
- [ ] 2.2 Convert registered DeepTasks tool configurations into Deep Agents-compatible tools where runtime invocation is supported.
- [ ] 2.3 Convert MCP server/tool capabilities into Deep Agents-compatible tool definitions or mark them unsupported before invocation.
- [ ] 2.4 Resolve DeepTasks skills into Deep Agents skill paths or prompt context without depending on chat2graph.
- [ ] 2.5 Map `ExecutionPolicy` and executor permissions into Deep Agents filesystem, shell, network, and HITL controls.

## 3. Deep Agents Executor Adapter

- [ ] 3.1 Refactor `DeepAgentAdapter` to invoke `create_deep_agent(...)` instead of performing only one model-provider chat call.
- [ ] 3.2 Build self-contained execution context from task description, inputs, upstream outputs, artifacts, facts, acceptance criteria, and prior evaluator lessons.
- [ ] 3.3 Normalize Deep Agents final responses, structured responses, tool evidence, artifacts, facts, and failures into `ExecutorResult`.
- [ ] 3.4 Add unsupported-runtime handling when dependencies, model capabilities, or required tools are unavailable.
- [ ] 3.5 Preserve existing `ExecutionService` executor contract so callers do not depend on Deep Agents internals.

## 4. Planner Enhancements

- [ ] 4.1 Update planning prompts to preserve original intent, conversation context, constraints, data, examples, paths, formulas, assumptions, and corrections.
- [ ] 4.2 Add executor-aware planning instructions that select DeepTasks executor hints rather than chat2graph expert fields.
- [ ] 4.3 Enforce minimum necessary decomposition while retaining verifiable acceptance criteria and dependency correctness.
- [ ] 4.4 Implement local task re-decomposition input construction from failed task context, upstream evidence, executor output, and evaluator lesson.
- [ ] 4.5 Validate replacement subgraphs using existing DAG validation before they can alter persisted plan state.

## 5. Step-Level Evaluator

- [ ] 5.1 Implement step-level evaluator service behavior for goal, input, upstream evidence, output, artifacts, facts, tool errors, and acceptance criteria.
- [ ] 5.2 Implement the four workflow statuses: `SUCCESS`, `EXECUTION_ERROR`, `INPUT_DATA_ERROR`, and `JOB_TOO_COMPLICATED_ERROR`.
- [ ] 5.3 Enforce status priority: `EXECUTION_ERROR` > `INPUT_DATA_ERROR` > `JOB_TOO_COMPLICATED_ERROR` > `SUCCESS`.
- [ ] 5.4 Generate evaluator lessons and routing recommendations for all non-success statuses.
- [ ] 5.5 Persist or expose evaluator status, lesson, confidence, evidence references, and selected routing action in run inspection data.
- [ ] 5.6 Add configuration behavior for disabling step-level evaluation and falling back to executor success routing.

## 6. Orchestration Recovery Routing

- [ ] 6.1 Route `SUCCESS` evaluations to normal step completion and dependency-ready scheduling.
- [ ] 6.2 Route `EXECUTION_ERROR` evaluations to same-step retry while retry attempts remain.
- [ ] 6.3 Route exhausted execution retries to step failure with the final evaluator lesson.
- [ ] 6.4 Route `INPUT_DATA_ERROR` evaluations to bounded upstream predecessor reset and current-step reset.
- [ ] 6.5 Downgrade or fail repeated input-data errors after the configured backtrack limit.
- [ ] 6.6 Route `JOB_TOO_COMPLICATED_ERROR` evaluations to bounded local re-decomposition and replacement subgraph scheduling.
- [ ] 6.7 Preserve lineage when a task is replaced by a re-decomposed subgraph.
- [ ] 6.8 Emit lifecycle events for every recovery decision with workflow status, action, lesson, attempts, and affected identifiers.

## 7. API And Observability

- [ ] 7.1 Extend run detail responses with step evaluation and recovery metadata without breaking existing clients.
- [ ] 7.2 Extend run event payloads with evaluator and recovery decision information.
- [ ] 7.3 Ensure approval pause/resume behavior remains compatible with Deep Agents HITL interruptions.
- [ ] 7.4 Document operational limits and configuration switches for Deep Agents execution and evaluator-driven recovery.

## 8. Verification

- [ ] 8.1 Add unit tests for Deep Agents adapter construction, unsupported runtime handling, policy mapping, and result normalization.
- [ ] 8.2 Add planner tests for information-preserving decomposition, executor-aware hints, minimum necessary task count, and invalid replacement DAG rejection.
- [ ] 8.3 Add evaluator tests for all four workflow statuses, status priority, lessons, and disabled-evaluator fallback behavior.
- [ ] 8.4 Add orchestration tests for retry, retry exhaustion, input backtracking, backtrack exhaustion, re-decomposition, and re-decomposition exhaustion.
- [ ] 8.5 Add integration tests for a complex Deep Agents-backed step with mocked tools and persisted run events.
- [ ] 8.6 Run formatting, type checking, unit tests, and OpenSpec validation for the completed change.
