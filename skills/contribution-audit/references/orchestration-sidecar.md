# Contribution audit orchestration sidecar

Direct audits need no sidecar. For composed audits, resolve the installed
`adaptive-workflow-orchestration` skill by identity. Use its
`references/orchestration-evidence-v1.md`, `references/native-executor-adapters.md`
and `schemas/orchestration-evidence-v1.schema.json`. From that skill run
`python3 -I -S -B scripts/validate_orchestration_evidence.py evidence.json`.
If unavailable, report validation N/D and withhold composed pass.

## Freeze before dispatch

Set `contract` to `orchestration-evidence/v1`. Bind `workflow_plan` with
`contract` = `dynamic-workflow-plan/v1`, `ref` and `sha256` of the accepted plan bytes.
Bind `domain_ledger` with `owner_skill` = `contribution-audit` and `ref` to the audit
ledger. Only the collector and ledger determine contributions, aliases and events.
Keep attempt history separate from those counts.

Use lowercase SHA-256. For canonical hashes encode UTF-8 JSON with sorted object
keys, compact separators, `ensure_ascii=False` and no non-finite numbers.

- Freeze the same ordered `axes` on every host. Pin their canonical array hash
  as `axis_plan_sha256`. Give each candidate a unique `axis_id`, `applicability`
  (applicable, not-applicable or unknown), `applicability_rationale` and, for
  not-applicable, `applicability_evidence` with `ref` and `sha256`. Unknown blocks.
- Set `mode` to REQUIRED or OPTIONAL. Use the portable ID alone in `skill`
  (e.g. `contribution-audit-integration`). Pin the exact installed version in
  the plan and in the nonempty `scope` object as `skill_version`, alongside
  repository, source revision, cutoff and axis bounds. Verify the bounded
  input against `input_sha256`. Assign one stable `logical_task_id` per
  `dedup_key_sha256`, the canonical hash of exactly `{skill, scope, input_sha256}`.
  Host, attempts, status and prose never change this key.
- REQUIRED uses `executor_separation` = `distinct-native-executor` and
  `fallback_policy` = `none`. Default OPTIONAL to the same. Only optional axes
  permitting reuse may share (`same-executor-allowed` on both). Only explicitly
  authorized OPTIONAL fallback may pin `direct-specialist`.
- Retain a separate observed `host_binding` per host, even when planned with
  empty `axis_results`. Record `host_id`, immutable `adapter_ref`, `capability_ref`,
  `capability_sha256` of snapshot bytes and `binding_sha256`. Compute the last
  as the canonical hash of exactly this flat object, using the plan digest for
  `workflow_plan_sha256` and the other pinned values under their own names.

```json
{
  "adapter_ref": "<adapter_ref>",
  "axis_plan_sha256": "<axis_plan_sha256>",
  "capability_ref": "<capability_ref>",
  "capability_sha256": "<capability_sha256>",
  "host_id": "<host_id>",
  "workflow_plan_sha256": "<workflow_plan.sha256>"
}
```

Keep independent pre-dispatch observations and pins outside returned evidence.
Recheck them before each start, retry and acceptance. Reject even an internally
consistent recomputed binding if it differs from the retained observation.

## Reconcile attempts and decide

For each applicable axis include an `axis_results` row with `axis_id`,
`logical_task_id`, `status` and ordered `attempts`. Give a `reason` for empty
attempts, including optional `not-run`. Record consecutive `attempt_number`
from 1, unique observed `attempt_id`, unchanged `logical_task_id` and
`dedup_key_sha256`, `route`, pinned `host_id` and `binding_sha256`, plus
`output_status` and `output_sha256` (null if unavailable).

For `native-worker`, repeat the pinned `adapter_ref`, record `adapter_status`
and the actual host-issued `native_executor_identity`. Require a recognized
adapter. Retries can retain an executor within one axis. Check all attempts,
including failures, for prohibited cross-axis reuse. For authorized optional
`direct-specialist`, use null identity and adapter ref and `not-applicable`
adapter status. Record permission and unavailability. Even if structurally
complete-eligible, label the axis and aggregate degraded in the domain report.

Use null for missing `trace_evidence`. Otherwise supply exactly `ref`, `sha256`
of observed trace bytes, `host_id`, `binding_sha256`, `input_sha256`, `attempt_id`,
`native_executor_identity` and `output_sha256` from that axis and attempt,
preserving nulls. Require fresh traces and distinct trace digests for every
required attempt, including earlier failures. A successful retry cannot repair
missing history.

Use only planned, complete, partial or blocked for `declared_status`.
Exit 1 means invalid. Exit 2 means valid planned, partial or blocked.
Exit 0 means complete-eligible structurally only. The validator always reports
`host_execution_verified: false`. Require at least one applicable REQUIRED axis,
all required work complete and no unresolved optional attempts for eligibility.
Missing required capability blocks. Missing required trace or output leaves
coverage partial.

Before domain pass independently verify actual adapter observations, native
sessions, trace bytes and bindings, exact source, inputs, outputs and typed
domain receipts against retained pins. For required integration worker proof,
after observing execution the parent supplies the actual `worker` receipt and
runs the integration specialist with `--require-worker`. Follow its
`references/handoff-contract.md` for the separate digest of the bundle excluding
`worker` (ASCII escaping enabled). Never manufacture a receipt from a sidecar.
Missing worker evidence remains unknown.
