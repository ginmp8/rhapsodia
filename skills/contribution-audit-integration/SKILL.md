---
name: contribution-audit-integration
description: Produce historical Git and provider integration evidence at an explicit UTC cutoff, separating source commit time, provider integration event and observation into a typed receipt with repository+SHA deduplication, fail-closed conflicts and explicit unknown states. Use standalone or for orchestrator worker handoff. Not for collecting Git history, specification grading, identity grading or deployment inference.
---

# Contribution Audit Integration

## Scope and routing

Standalone specialist for historical Git/PR integration evidence. It works without workers or parent orchestration and returns a typed evidence receipt from bounded, sanitized evidence. The orchestrator may later invoke a real worker with the exact bounded input and require its receipt separately; this skill never fabricates worker invocation.

Use when a historical audit needs cutoff-aware integration classification, deduplication of commit/event evidence, or an orchestrator handoff for integration evidence. Do not use for local Git collection (`contribution-audit` owns `scripts/collect.py`), specification grading (`deterministic-pr-audit`), or full contribution narrative. This package never duplicates the collector.

## Workflow

1. Obtain authoritative local collection from the existing contribution-audit collector (`python3 -I -S -B scripts/collect.py ...` from that skill) or authorized read-only provider evidence. Freeze repository, full SHAs, refs, pinned parents/baseline and observation time. Do not re-implement collection or deduplication by repository+SHA.
2. Build the bounded evidence bundle per `schemas/evidence-bundle.schema.json`: contributions with source commit time, pinned parents/baseline and optional collector delta class; provider events with separate event time, provider coverage, pinned base ref/SHA and merged flag; optional current_state and worker receipt. Keep source commit time, provider integration event time and observation time separate.
3. Run the deterministic stdlib helper: `python3 -I -S -B scripts/validate_evidence.py --input bundle.json`; add `--require-worker` only when the orchestrator requires an actual completed worker receipt.
4. Read the typed receipt per `schemas/evidence-receipt.schema.json` before any interpretation. Exit 0 means status `ready`; exit 2 means explicit `unknown`, `conflicting` or `invalid` and must not be reported as verified integration.
5. For orchestrator handoff, pass the exact bounded input and typed receipt. The orchestrator invokes the real worker and supplies its actual receipt; missing input or receipt remains explicit unknown rather than a simulated invocation.

## Core rules and invariants

- `collect.py` remains authoritative for local Git collection and repository+SHA deduplication; never create a parallel collector.
- Keep timestamps separate: source commit time, provider-recorded integration event time and observation UTC. Cutoff comparison is inclusive (`event_time <= cutoff`). Provider events after `observed_at` are `invalid` because they cannot be observed yet.
- A known future integration event with `complete` coverage is `excluded-by-cutoff`; absent or incomplete provider evidence is `unknown` regardless of event time. Never collapse those states.
- A contribution object before the cutoff counts once in code separately from a future integration event. At or after the cutoff, include the integration once and never double-count code.
- Duplicate identical repository+SHA or event IDs deduplicate; contradictory duplicate timestamps or fields fail closed as `conflicting`.
- Never infer historical base membership from current ancestry or a synthetic PR merge SHA. Three topic-head publications or a synthetic PR merge SHA with `merged=false` are not integration.
- Pinned parent/baseline SHAs are exact evidence; do not substitute moving refs or later state.
- Whitespace normalization from the collector is a candidate only, never semantic proof.
- Never grade identities or infer claims from a commit name/message; never infer deployment from CI, merge or event presence.
- Missing evidence, incomplete provider coverage or a required missing worker receipt is explicit `unknown`. With `--require-worker`, a completed worker receipt must include a matching canonical `input_sha256`; standalone use requires no worker or digest.

## Output contract

The receipt records repository, cutoff, observation UTC, worker receipt state, deduplicated contributions (code count, delta class with `semantic_proof: false`, integration status/count/event IDs), deduplicated events with dispositions, and totals. Schema: `schemas/evidence-receipt.schema.json`. The helper never executes Git, network calls, workflows, deployments or identity grading.

## Stop conditions

Stop and report unknown/conflicting/invalid when input is malformed or contains unsupported fields, pinned SHAs/timestamps are missing or ambiguous, duplicate records contradict, provider coverage is incomplete, cutoff is unclear, or a required worker receipt is absent. Do not weaken checks or infer a substitute value.

## Resources

- [Integration evidence semantics](references/integration-evidence.md): timestamp model, cutoff table, non-integration cases and acceptance limits.
- [Typed handoff contract](references/handoff-contract.md): standalone flow, orchestrator worker receipt and exact bounded input digest.
- [Evidence bundle schema](schemas/evidence-bundle.schema.json) and [evidence receipt schema](schemas/evidence-receipt.schema.json).
- `scripts/validate_evidence.py` and `tests/test_validate_evidence.py`: deterministic validation and historical one-second boundary tests.
- `evals/activation-scenarios.json`: routing and non-activation examples.
