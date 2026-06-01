## 1. Spec Format Conversion

- [x] 1.1 Add `## Purpose` sections to all active capability specs.
- [x] 1.2 Replace active-spec delta headings with final `## Requirements` headings.
- [x] 1.3 Preserve existing requirement names, normative text, and scenarios during conversion.

## 2. Governance Spec

- [x] 2.1 Add the `openspec-spec-governance` active spec during archive.
- [x] 2.2 Document strict validation and counted requirement expectations.

## 3. Verification

- [x] 3.1 Run `openspec list --specs` and verify each existing spec reports non-zero requirements.
- [x] 3.2 Run `openspec validate --all --strict` and resolve formatting failures.
- [x] 3.3 Confirm no application source files changed as part of this documentation-only change.
