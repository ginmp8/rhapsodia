---
name: code-standards-review
description: "Standards-axis review of a frozen code diff against documented repository conventions and advisory maintainability heuristics. Use standalone or as the Standards axis in a combined review; not for requirement delta, security, deterministic PR grades, exhaustive audits, fixes or approval."
---

# Code Standards Review

## Mission and boundaries

Review one frozen diff for **Standards** only: documented repository conventions,
enforceable violations, and cautious maintainability observations. This specialist
is directly callable in a single context with **zero worker or orchestrator
dependency**. It never orchestrates other contexts and never requires a particular
host adapter.

Use for a focused standards pass. Do not cover requirement-to-diff delta
(`pr-spec-delta-review`), exhaustive requirement/behavior/test-oracle coverage
(`audit-spec-implementation`), requirement extraction (`spec-criteria-extractor`),
security findings (`secure-code-review`, `bug-security-hunter`), deterministic
grades/history (`deterministic-pr-audit`), or fixes/approval (`Magia`). In combined
review, only the orchestrator discovers host capability and assembles receipts.

## Workflow

1. Confirm the pinned repository, immutable base, candidate HEAD, frozen diff
   identity, and `input_digest`. Reject empty or changing scope; re-check HEAD
   before returning. Use direct Git or a source-linked connector diff and state
   which identities remain unverified.
2. Load the authoritative repository rules (`CODING_STANDARDS.md`,
   `CONTRIBUTING.md`, lint/type/test config and scoped conventions). Record rule
   path/lines. Never invent a rule or present a heuristic as a repo standard.
3. Inspect changed hunks and only directly relevant context. Treat deterministic
   lint/type/test results as evidence, not fresh expert findings. Report what was
   not run and do not infer runtime behavior from a hunk, test name, or green CI.
4. Report enforceable violations with rule citation, hunk location, consequence,
   severity, reproducible trigger or code evidence, and corrective direction.
5. Apply [smell baseline](references/smell-baseline.md) only as advisory
   observations, subordinated to documented conventions and deterministic checks;
   include a counterexample or why it may be acceptable.
6. Fill the [standards contract](references/standards-review-contract.md) output,
   including scope, digest, result status, and evidence limitations. In orchestrated
   mode return this as the Standards handoff; the orchestrator records the actual
   observed context receipt. Standalone output is one-context evidence, not two-axis
   independent coverage.

## Output contract and stop conditions

Report `skill="code-standards-review"`, scope, `input_digest`, `result.status`
(`complete`, `partial`, `blocked`, `unverified`), Standards findings, advisory
smells, and evidence/unrun limitations. Stop as `blocked` without a standard verdict
when the frozen scope or repository rules are unavailable; stop as `partial` when
only part of the scoped diff could be inspected. Never copy sensitive code into
public output and never post, approve, merge, push, or rewrite history/specs.

## Host portability

The workflow uses ordinary file, diff, and command evidence available to the
current agent context. Host-specific dispatch metadata belongs only to the
orchestrator; it never changes this logical procedure or output contract.
