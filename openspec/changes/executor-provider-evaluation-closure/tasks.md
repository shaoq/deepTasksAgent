## 1. Provider Role Defaults

- [x] 1.1 Add storage for provider role assignments.
- [x] 1.2 Add APIs to list, inspect, and update role default assignments.
- [x] 1.3 Update `ModelProviderFactory.get_default_model(role)` to honor assignments and report disabled or missing providers clearly.
- [x] 1.4 Keep provider configuration service separate from runtime provider factory construction.
- [x] 1.5 Add provider repository methods for provider records and role-default assignments.

## 2. Executor Availability And Adapters

- [x] 2.1 Extend executor metadata with executable support status.
- [x] 2.2 Update registry lookup to distinguish available, approval-gated, blocked, and unsupported executors.
- [x] 2.3 Implement or explicitly gate local tool, MCP, skill, LLM, and DeepAgent adapter paths according to supported MVP behavior.
- [x] 2.4 Split backend-specific executor adapter code into focused modules.
- [x] 2.5 Keep executor registry metadata lookup separate from adapter invocation logic.

## 3. Skill Runtime Context

- [x] 3.1 Add skill lookup by task executor hint or selected skill name.
- [x] 3.2 Inject skill instructions and metadata into LLM or DeepAgent execution context.
- [x] 3.3 Return clear errors for missing or unloadable skills before executor invocation.
- [x] 3.4 Keep SKILL.md parsing separate from runtime skill-context assembly.

## 4. Execution Evidence Persistence

- [x] 4.1 Persist normalized executor output and error details on steps.
- [x] 4.2 Persist returned facts and artifacts with run and step links.
- [x] 4.3 Emit events for unsupported executors, executor success, executor failure, and evidence persistence.

## 5. Evaluation Closure

- [x] 5.1 Update deterministic evaluation to read acceptance criteria, expected outputs, step outputs, facts, artifacts, and confidence metadata.
- [x] 5.2 Keep model-backed evaluation optional and preserve deterministic evidence as the primary signal.
- [x] 5.3 Add tests for missing item detection using persisted execution evidence.
- [x] 5.4 Move evaluation record persistence and evidence queries behind focused storage/service helpers.

## 6. Verification

- [x] 6.1 Add tests for provider role assignment and fallback behavior.
- [x] 6.2 Add tests for unsupported executor reporting and skill-context injection.
- [x] 6.3 Run `openspec validate --all --strict` and `pytest -q`.
