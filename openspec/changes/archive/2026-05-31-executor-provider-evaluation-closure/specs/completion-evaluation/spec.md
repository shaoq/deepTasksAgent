## MODIFIED Requirements

### Requirement: Evidence-based evaluation
The system SHALL evaluate run completion using persisted task statuses, acceptance criteria, expected outputs, step results, events, facts, artifacts, executor evidence, and optional LLM review.

#### Scenario: Completed run is evaluated
- **WHEN** a run reaches a terminal state
- **THEN** the system SHALL produce an evaluation containing completion score, quality score, evidence, missing items, residual risks, and recommendation

#### Scenario: Step output provides evidence
- **WHEN** a completed step has normalized output, facts, artifacts, or confidence metadata
- **THEN** the evaluation SHALL include that persisted data as evidence

### Requirement: Missing item detection
The system SHALL identify acceptance criteria or expected outputs that lack supporting persisted evidence.

#### Scenario: Acceptance criterion is unmet
- **WHEN** an acceptance criterion has no matching completed step, artifact, fact, executor output, or evaluator evidence
- **THEN** the evaluation SHALL include it in missing items

### Requirement: Evaluation persistence
The system SHALL persist evaluations as immutable records linked to plans, runs, task steps, and evidence references.

#### Scenario: Evaluation is retrieved later
- **WHEN** the user requests a previous run evaluation
- **THEN** the system SHALL return the stored evaluation without recomputing it by default
