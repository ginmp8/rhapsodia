# Worker and receipt contract

## At a Glance

- **Purpose:** Define the worker evidence required for a broad application security audit and the meaning of the standard-library receipt validator's result.
- **Load when:** Compiling `dynamic-workflow-plan/v1`, dispatching domain workers, reviewing cross-domain evidence, or interpreting a receipt validation result.
- **Decision impact:** Requires one pinned source, finite runtime ceilings, unique worker/session/context receipts, result and receipt digests, actual host-trace references, independent review, evidence-backed N/A, and a unique finding partition.

## Contents

- Shared orchestration sidecar
- Plan and worker receipts
- Independent review and synthesis
- Validator result and limits

## Shared orchestration sidecar

The existing application-security-audit-receipt/v1 stays intact for domain-specific findings. Every newly composed multi-surface or full audit also carries an orchestration-evidence/v1 sidecar from adaptive-workflow-orchestration, bound to the same accepted plan ref and SHA-256. The sidecar declares all scenario applicability, REQUIRED/OPTIONAL mode, owner skill, scope, input digest, logical task identity, and dedup key before dispatch; its results bind attempts to native executor, adapter, trace, output digest, and status. The sidecar's domain_ledger ref points to this audit receipt or its authoritative collector record.

Validate both contracts for a composed audit. The existing receipt fixtures and v1 validator remain the domain-level compatibility surface; they do not replace the shared sidecar. A direct single-domain route does not produce either a worker plan or this sidecar.

## Plan and worker receipts

The audit router consumes the existing `dynamic-workflow-plan/v1` contract and runtime capabilities. It does not compile or execute a new runtime. Store or identify the exact accepted plan and its SHA-256 in the audit receipt. The plan must keep finite ceilings, `max_parallel <= max_workers <= max_total_agents`, one execution round, and zero automatic retries. `max_workers` must cover each applicable domain plus the independent reviewer; runtime-enforced ceilings must also leave room for the coordinator.

Pin one source identity before dispatch: a full Git object ID plus a canonical content/tree digest, or a supplied artifact identity plus content digest. Every worker and the reviewer repeat that exact identity. Assign each applicable scenario to one different actual worker/session. Give each a fresh bounded context record with a unique reference, context digest, and positive byte ceiling. Host runtime context limits are authoritative; a recorded budget does not prove enforcement.

Each result records reviewed surfaces, hashed evidence references, finding reference IDs, status, and an SHA-256 of canonical result JSON. Each worker receipt records source identity, owner, worker/session IDs, fresh-context receipt, host-trace reference plus digest, and an SHA-256 over the receipt fields excluding `receipt_sha256`. Do not place secrets, raw logs, tokens, or full sensitive snippets in receipts.

Scenario planning lists all nine registry IDs exactly once. Use `applicable`, `not-applicable`, or `unknown`. N/A needs a reason and at least one evidence reference with a SHA-256. Unknown remains unresolved and prevents a complete-ready structure.

## Independent review and synthesis

After worker results, an independent `bug-security-hunter` session uses a different worker and session identity and its own fresh bounded context. It records every worker receipt digest and host-trace reference it reviewed, matches the same pinned source, and supplies its own result, receipt digest, and host-trace reference. A reviewer receipt cannot be replaced by coordinator self-review.

The coordinator assigns each domain and reviewer finding reference to exactly one final group. A group may combine duplicate source findings under one unique `dedupe_key`; distinct final groups cannot share a finding ID or dedupe key. Preserve all source references. Mark a rejected candidate `not-a-finding` with a reason. Count final findings from unique groups rather than summing worker counts.

## Validator result and limits

Run `python scripts/validate_audit_receipt.py <receipt.json>`. Exit 0 means the receipt is structurally complete-eligible; exit 2 means a valid partial/blocked record; exit 1 means invalid or unsupported evidence. Plan-only and checklist-only records cannot become complete-eligible. A claimed complete status with missing workers, source mismatch, unknown applicability, missing traces, missing review, invalid digests, or incomplete synthesis fails.

The validator verifies JSON shape, owner mapping, identity equality, uniqueness, bounded context fields, budgets, digest consistency, N/A evidence references, reviewer coverage, and finding partitioning. It does not dispatch workers, authenticate session IDs, validate trace contents, prove the runtime enforced budgets, or establish that evidence is true. Before a final complete audit claim, the host's actual trace must be available and independently checked against each worker/session/context and the reviewer receipt. If the host cannot provide that proof, report partial or blocked.
