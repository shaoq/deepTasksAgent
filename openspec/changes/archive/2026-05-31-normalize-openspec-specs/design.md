## Context

Current active specs under `openspec/specs/*/spec.md` still use archived delta headings such as `## ADDED Requirements`. The active spec parser expects final spec files with `## Purpose` and `## Requirements`, so tooling cannot count or validate requirements.

## Goals / Non-Goals

**Goals:**
- Convert active specs to the final spec shape expected by the current OpenSpec CLI.
- Preserve all existing capability requirements and scenarios.
- Add a small governance spec so future changes do not reintroduce invalid active spec format.
- Keep the change documentation-only.

**Non-Goals:**
- Do not modify application source code.
- Do not alter the semantic meaning of existing requirements.
- Do not add implementation tasks for runtime behavior gaps.

## Decisions

- Use a mechanical conversion for existing specs: `## ADDED Requirements` becomes `## Requirements`, and a concise `## Purpose` is added to each file.
- Preserve requirement headings exactly where possible so future deltas can use `MODIFIED Requirements` against stable names.
- Add `openspec-spec-governance` as a new process capability instead of mixing validation rules into a runtime capability.
- Validate with both `openspec list --specs` and `openspec validate --all --strict`.

## Risks / Trade-offs

- Existing specs may contain requirements that current code does not fully satisfy -> this change intentionally preserves them so later implementation changes can close the gaps.
- A mechanical conversion could accidentally alter normative wording -> review diff for each spec before marking tasks complete.
- Adding a governance capability introduces a non-runtime spec -> acceptable because the project relies on OpenSpec as a tracked delivery contract.

## Migration Plan

- Convert each active spec in place.
- Run strict validation and verify requirements are counted.
- If validation fails, fix spec formatting only; do not use this change to revise product behavior.
