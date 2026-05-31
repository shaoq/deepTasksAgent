## Purpose

Define how DeepTasks evaluates whether a run is complete, what evidence supports the judgment, and how evaluation records are persisted for later retrieval.

## Requirements

### Requirement: Evidence-based evaluation
The system SHALL evaluate run completion using task statuses, acceptance criteria, events, facts, artifacts, executor results, and optional LLM review.

#### Scenario: Completed run is evaluated
- **WHEN** a run reaches a terminal state
- **THEN** the system SHALL produce an evaluation containing completion score, quality score, evidence, missing items, residual risks, and recommendation

### Requirement: Evaluation persistence
The system SHALL persist evaluations as records linked to plans, runs, task steps, and evidence references.

#### Scenario: Evaluation is retrieved later
- **WHEN** the user requests a previous run evaluation
- **THEN** the system SHALL return the stored evaluation without recomputing it by default

### Requirement: Missing item detection
The system SHALL identify acceptance criteria or expected outputs that lack supporting evidence.

#### Scenario: Acceptance criterion is unmet
- **WHEN** an acceptance criterion has no matching completed task, artifact, fact, or evaluator evidence
- **THEN** the evaluation SHALL include it in missing items

### Requirement: Recommendation
The system SHALL recommend one of complete, continue, or needs_review based on evaluation scores, missing items, failures, and risks.

#### Scenario: Run needs review
- **WHEN** a run completed with low confidence or unresolved risk
- **THEN** the evaluation SHALL recommend needs_review
