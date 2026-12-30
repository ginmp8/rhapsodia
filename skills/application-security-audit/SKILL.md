---
name: application-security-audit
description: Coordinate authorized, read-only web application security reviews across secrets, identity, access control, inputs, APIs, browser policy, deployment, dependencies, and data. Use for multi-surface or full audits; route a single-domain request directly to its specialist. No live intrusive scans or remediation.
---

# Application Security Audit

## Purpose and route

Coordinate scoped, evidence-backed reviews of web applications. Use this skill for a multi-surface or full audit. For one domain, route directly to its owner without creating a worker. This skill owns routing, worker receipts, cross-domain challenge, deduplication, and synthesis; each specialist owns its domain checks.

## Quick start

1. Confirm target and read-only authorization, requested surfaces, available source, and limits. Pin one immutable source identity before analysis.
2. Load [scenario ownership and source basis](references/scenario-ownership.md). Mark each of the nine scenarios applicable, not applicable with evidence, or unknown.
3. For a broad audit, freeze an orchestration-evidence/v1 sidecar with each scenario's applicability, REQUIRED/OPTIONAL mode, owner skill, scope, input digest, and logical task identity before dispatch. Then compile a finite `dynamic-workflow-plan/v1` using `adaptive-workflow-orchestration` when available. Give every applicable scenario to a distinct actual worker session with fresh bounded context, the same source identity, read-only scope, and a result receipt. Keep parallelism and total workers within runtime-enforced ceilings.
4. After worker results, assign a different actual session using `bug-security-hunter` for an independent cross-domain challenge. It must review the pinned source, findings, coverage, worker receipts, and host traces.
5. One coordinator deduplicates findings and synthesizes coverage. For composed audits, validate the shared sidecar with the orchestration-evidence/v1 validator as well; the direct single-domain route skips that requirement. Validate the receipt with `scripts/validate_audit_receipt.py <receipt.json>`.

## Rules

- Capability detection comes before dispatch. If true workers or inspectable host traces are unavailable, return `partial` or `blocked`; inline reasoning is not an independent worker. A plan, checklist, or valid digest alone never proves execution.
- Keep every worker read-only. Do not run live intrusive scans, exploit payloads, evasion, credential use, bypass attempts, destructive tests, or target changes. Use supplied evidence, source/config review, existing tests, and safe local synthetic fixtures only when authorized.
- Authentication and authorization are separate. CORS is not authorization. Delegate each concern according to the owner map; secrets remain with `secure-code-review`, and the broad cross-check remains with `bug-security-hunter`.
- Unknown scope, failed workers, missing evidence, missing host traces, or missing independent review prevent a complete audit. N/A requires a reason and hashed evidence reference.
- Only the coordinator owns audit state and finding deduplication. Workers do not modify source or each other's state. No automatic remediation, approval, or security guarantee.

## Output contract and stop conditions

Return pinned source identity; requested scope; all nine scenario dispositions and owners; worker/session identities and receipt digests; host trace references; independent reviewer identity and result; deduplicated findings with source references; coverage gaps; and `complete`, `partial`, or `blocked` status. The validator checks structure and digest consistency only; inspect actual native host traces before claiming worker execution.

Stop or return a bounded partial result when authorization, source identity, evidence access, worker capability, or a required safe local fixture is absent. Stop dispatch when a worker crosses scope or requests a prohibited action.

## Direct resources

- [Scenario ownership, evidence rules, and sources](references/scenario-ownership.md)
- [Worker and receipt contract](references/receipt-contract.md)
- Composed audits also import orchestration-evidence/v1 from adaptive-workflow-orchestration; direct specialist routing has no new contract dependency.
- [Exact scenario owner registry](contracts/scenario-owners.json)
- [Receipt validator](scripts/validate_audit_receipt.py) and [validator tests](tests/test_validate_audit_receipt.py)
- [Frozen activation routes](evals/activation-scenarios.json), [direct-versus-worker route cases](evals/routing-cases.json), and [receipt cases](evals/receipt-scenarios.json)
