---
name: code-review
description: "Orchestrate a combined frozen-diff code review across two predeclared axes: Standards through code-standards-review and Spec through pr-spec-delta-review, each in a separate observed host-native context. Use for combined two-axis review; not for single-axis review, exhaustive implementation audits, fixes, approval or merge."
---

# Code Review

## Mission and boundaries

Combined review of one frozen diff across two required, predeclared axes:
**Standards** (`code-standards-review`) and **Spec** (`pr-spec-delta-review`).
This skill is a thin orchestrator: it owns scope pinning, host capability discovery,
logical planning, dispatch, and receipt/report assembly. It does not redo either
specialist's analysis. Each specialist is directly callable standalone with no
orchestrator, adapter, or worker dependency.

Use only when both axes are requested for the same frozen scope. Route single-axis
requests directly to the owning specialist. Do not use for exhaustive
requirement-to-behavior/test-oracle coverage (`audit-spec-implementation`),
deterministic PR grades/history (`deterministic-pr-audit`), security hunting
(`bug-security-hunter`), secret review (`secure-code-review`), fixes (`Magia`),
or approval/merge decisions.

## Workflow

1. Pin repository identity, immutable base, candidate HEAD, frozen diff identity
   (`git diff BASE...HEAD` or a connector-pinned equivalent), and normative spec
   sources. Reject missing, empty, or changing refs; state direct-Git limits.
   Compute the canonical `input_digest` and build the logical plan with the
   [orchestration contract](references/orchestration-contract.md) and
   [contract helper](scripts/orchestrator_contract.py). The plan is identical on
   every host and contains no capability or vendor fields.
   For composed review, prefer the canonical shared command
   `scripts/orchestrator_contract.py assemble-shared --sidecar-json <JSON>`: it loads
   the shared `adaptive-workflow-orchestration` validator from its skill-relative path
   and structurally validates a frozen `orchestration-evidence/v1` sidecar whose axes
   are exactly applicable REQUIRED `standards`→`code-standards-review` and
   `spec`→`pr-spec-delta-review`, each `distinct-native-executor`, sharing one frozen
   scope and input digest. It rejects mismatched axes/skills, propagates
   `invalid`/`partial`/`blocked`/`complete-eligible`, always reports
   `host_execution_verified=false`, and synthesizes no evidence. Standalone
   specialists require no orchestrator, sidecar, or shared contract import.
2. In this orchestrator only, query the host's actual native context facility
   for independent worker contexts. Record identified host and adapter ids,
   capability, observed evidence, and session/trace identity with digest. Static
   metadata or a declared adapter file is not observed capability.
3. If independent contexts are not observed as available, emit `blocked` with the
   missing capability and submit only the logical plan. Optional direct specialist
   fallback requires explicit plan or request permission (default false), is
   one-context standalone work, and **cannot satisfy required combined coverage**.
4. When capability is observed, dispatch one actual host-native context per axis,
   using the same logical plan fields. No vendor delegation syntax belongs in a
   specialist; the specialist receives only its pinned scope, digest, normative
   inputs, and host-supplied context identity.
5. Require a distinct receipt per axis containing skill, scope, input digest,
   observed host/adapter context identity/trace digest, and observed result
   evidence. Match every receipt to the pinned capability host/adapter; validate
   receipts with the helper; never infer traces or turn structural fixtures into
   host-support evidence. Track logical scenario identity (axis/skill/scope/input
   digest) separately from execution attempt identity so retries with different
   wording or status stay distinct attempts while coverage stays status-dependent.
6. Assemble separate **Standards** and **Spec** reports. `complete` requires valid
   receipts from two distinct observed contexts, one per required axis. Emit
   `partial` if only some required axes have valid coverage. Emit `blocked` when
   capability or required coverage is absent. Re-check candidate HEAD before
   concluding; changed HEAD invalidates the frozen scope.

## Output contract and compatibility

Report `contract_version`, pinned scope, `input_digest`, logical plan, capability
observation, required/missing axes, per-axis receipt validation, and separate
Standards and Spec findings with locations, consequence, corrective direction,
and unrun checks. Never average axes. Prefer `assemble-shared` for composed
review; the older `assemble` subcommand remains explicitly legacy compatibility,
and neither its legacy/direct output nor standalone specialist calls satisfy
shared required coverage. Preserve legacy `code-review` reports and
v0 receipts as readable `legacy_non_independent` inputs, not required coverage.
Reuse `deterministic-pr-audit` for deterministic history/dedup and keep existing
receipts owned by other packages by reference; do not create a parallel history
or mutate their receipts.

## Invariants and stop conditions

- A hunk, test name, or green CI is not runtime proof; state what was not run.
- Never present one context, sequential passes, or optional direct fallback as
  independent combined coverage; never claim host support without observed trace.
- No sensitive-code copying into public comments, no posting, approval, merge,
  push, or history/spec rewriting.
- Stop with `blocked`/`partial` when scope, host capability, observed receipts,
  or normative spec input is unavailable; do not invent criteria or verdicts.
- Keep [legacy smell path](references/smell-baseline.md) as a compatibility
  pointer; canonical Standards heuristics live in `code-standards-review`.

## Host portability

The logical plan, contracts, receipts, and report procedure are host-neutral.
Only this orchestrator converts discovered host context capability into dispatch;
structural metadata never replaces observed execution evidence.
