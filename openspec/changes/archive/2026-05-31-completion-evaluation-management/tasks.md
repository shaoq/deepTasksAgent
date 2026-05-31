## 1. Evaluation Core

- [x] 1.1 Define evaluation schemas for scores, evidence, missing items, risks, and recommendation.
- [x] 1.2 Implement deterministic evaluation from task statuses, acceptance criteria, facts, and artifacts.
- [x] 1.3 Add optional model-backed evaluation using the model provider factory.
- [x] 1.4 Persist immutable evaluation records linked to runs and evidence.

## 2. Management APIs

- [x] 2.1 Add task, plan, run, and step listing endpoints.
- [x] 2.2 Add run progress summary endpoint.
- [x] 2.3 Add fact and artifact retrieval endpoints.
- [x] 2.4 Add final result summary and evaluation retrieval endpoints.

## 3. Result Semantics

- [x] 3.1 Implement missing item detection against acceptance criteria.
- [x] 3.2 Implement recommendation calculation for complete, continue, and needs_review.
- [x] 3.3 Add residual risk reporting in result summaries.

## 4. Verification

- [x] 4.1 Add evaluation tests for completed, failed, partial, and needs-review runs.
- [x] 4.2 Add management API tests for listing, progress, facts, artifacts, and summaries.
- [x] 4.3 Add mocked model evaluation tests.
