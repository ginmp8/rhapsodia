---
name: pr-spec-delta-review
description: "Spec-axis review comparing one frozen code diff against supplied original requirement or issue text to classify implemented, missing, partial, unrequested and contradicted scope. Use standalone or as the Spec axis; not for requirement extraction, exhaustive implementation audits, standards or security."
---

# PR Spec Delta Review

## Mission and boundaries

Review the **Spec** axis for one frozen diff: compare the changed behavior with
the supplied original requirement/issue text and classify scope delta. This
specialist is directly callable in a single context with **zero worker or
orchestrator dependency**. It never orchestrates other contexts and never requires
a particular host adapter.

Boundaries: `spec-criteria-extractor` owns turning raw requests into criteria; this
skill consumes supplied normative text and labels ambiguity instead of inventing
criteria. `audit-spec-implementation` owns exhaustive requirement-to-reachable-
behavior and test-oracle coverage; this is a bounded diff delta. Do not do
Standards review (`code-standards-review`), security review (`secure-code-review`,
`bug-security-hunter`), deterministic grading/history (`deterministic-pr-audit`),
or fixes/approval (`Magia`). In combined review, only the orchestrator discovers
host capability and assembles receipts.

## Workflow

1. Confirm pinned repository, immutable base, candidate HEAD, frozen diff identity,
   `input_digest`, and original requirement source identity. Reject empty/changing
   scope; recheck HEAD before returning. Use direct Git or a source-linked connector
   diff and disclose unverified identities.
2. Read the original requirement/issue text as normative input. Quote or cite exact
   sections; do not rewrite the issue, invent acceptance criteria, or treat a code
   comment/tests as the original requirement.
3. Inspect changed hunks and relevant call sites for each requirement item. Classify
   `implemented`, `missing`, `partial`, `unrequested`, or `contradicted`, with hunk
   and requirement citations, consequence, and evidence limits.
4. Separate actionable delta findings from assumptions. A hunk, test name, or green
   CI is not runtime proof; state unrun checks and any reachability uncertainty.
   Route exhaustive behavior/oracle proof to the owning skill.
5. Fill the [delta contract](references/spec-delta-contract.md) output with scope,
   digest, result status, and evidence limitations. In orchestrated mode return this
   as the Spec handoff; the orchestrator records the actual observed context receipt.
   Standalone output is one-context evidence, not two-axis independent coverage.

## Output contract and stop conditions

Report `skill="pr-spec-delta-review"`, scope, `input_digest`, `result.status`
(`complete`, `partial`, `blocked`, `unverified`), per-requirement delta
classifications, and evidence/unrun limitations. Stop as `unverified` when no
normative requirement source exists; stop as `blocked` when the frozen scope or source
is unavailable; stop as `partial` when only part of the scoped diff could be
inspected. Never copy sensitive code into public output and never post, approve,
merge, push, or rewrite history/specs.

## Host portability

The workflow uses ordinary file, diff, and command evidence available to the
current agent context. Host-specific dispatch metadata belongs only to the
orchestrator; it never changes this logical procedure or output contract.
