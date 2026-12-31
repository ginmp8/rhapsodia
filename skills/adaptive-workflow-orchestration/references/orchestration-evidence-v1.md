# orchestration-evidence/v1

## At a Glance

- **Purpose:** Bind composed workflow axes to pre-dispatch scope and applicability, then record attempts, native executor identities, trace evidence, and outcomes without replacing domain ledgers.
- **Load when:** A domain owner composes multiple review or collection axes under an existing workflow plan.
- **Decision impact:** A required axis cannot silently become direct work; retries remain tied to one logical task; missing capability, trace, or evidence cannot be presented as complete.

## Contents

- Sidecar and plan binding
- Axis and attempt fields
- Completion and compatibility

## Sidecar and plan binding

Each orchestration-evidence/v1 sidecar records one host's evidence for one accepted plan. Supported plan contracts are dynamic-workflow-plan/v1, workflow-plan/v1, and workflow-plan/v2. Existing handoff contracts can transport or refer to this sidecar without changes.

The axis-plan digest is SHA-256 of the UTF-8 canonical JSON encoding of the ordered axes array, using sorted object keys, compact separators, ensure_ascii false, and no non-finite numbers. The sidecar does not alter the accepted plan bytes.

The top-level fields are `contract` (exactly `orchestration-evidence/v1`), `workflow_plan` (contract, ref, sha256), `domain_ledger` (owner_skill, ref), `axes`, `axis_plan_sha256`, `host_binding`, `axis_results` and `declared_status` (planned, complete, partial or blocked).

Freeze `host_binding` before dispatch, even for a planned record with an empty `axis_results` array. Keep identical ordered `axes` and `axis_plan_sha256` across hosts. Each host gets its own binding and attempt history. Planning alone never supplies execution evidence.

`host_binding` contains exactly `host_id`, `adapter_ref`, `capability_ref`, `capability_sha256` and `binding_sha256`. The first three identify the host, immutable adapter version and capability snapshot. Each is a nonblank string of at most 512 characters. `capability_sha256` hashes the referenced snapshot bytes. SHA-256 values use 64 lowercase hexadecimal digits.

Compute `binding_sha256` with the same canonical JSON encoding as the axis plan. Hash exactly this flat object, substituting the indicated string values. Exclude the binding digest itself.

~~~json
{
  "adapter_ref": "<host_binding.adapter_ref>",
  "axis_plan_sha256": "<axis_plan_sha256>",
  "capability_ref": "<host_binding.capability_ref>",
  "capability_sha256": "<host_binding.capability_sha256>",
  "host_id": "<host_binding.host_id>",
  "workflow_plan_sha256": "<workflow_plan.sha256>"
}
~~~

## Axis and attempt fields

Every axis declaration pins:

- axis_id and applicability: applicable, not-applicable, or unknown;
- applicability_rationale, with applicability_evidence containing ref and sha256 for not-applicable;
- mode: REQUIRED or OPTIONAL;
- skill, scope, input_sha256, and logical_task_id;
- dedup_key_sha256, executor_separation, and fallback_policy.

Compute dedup_key_sha256 as SHA-256 of UTF-8 canonical JSON for the object containing exactly skill, scope, and input_sha256, with sorted object keys, compact separators, ensure_ascii false, and no non-finite numbers. Equal dedup keys identify equal skill/scope/input work. A different tuple that claims the same key is invalid. logical_task_id remains stable across retries; attempt_id is unique per attempt and is never the dedup key.

Each axis result references axis_id and logical_task_id and retains all attempts. Each attempt pins attempt_number, attempt_id, logical_task_id, dedup_key_sha256, route, host_id, binding_sha256, native_executor_identity, adapter_ref, adapter_status, trace_evidence, output_status and output_sha256. All attempts repeat the cell's host_id and binding_sha256. A native-worker also repeats the pinned adapter_ref and records the host-issued worker or session ID. A direct-specialist records null native_executor_identity and adapter_ref with adapter_status not-applicable.

Use null for unavailable trace evidence. Otherwise `trace_evidence` contains exactly these eight fields.

| Fields | Source |
| --- | --- |
| `ref`, `sha256` | Reference to the observed trace and SHA-256 of its bytes |
| `host_id`, `binding_sha256` | Pre-dispatch host binding |
| `input_sha256` | Declared axis input digest |
| `attempt_id`, `native_executor_identity`, `output_sha256` | Corresponding attempt values, including null for direct identity or unavailable output |

Mismatched fields invalidate the record. Each REQUIRED attempt, including a failed attempt followed by a retry, needs its own trace for aggregate completion. Repeated trace hashes across REQUIRED attempts are invalid even when references differ.

## Completion and compatibility

Set mode before dispatch and include it in axis_plan_sha256. REQUIRED axes must use a native-worker route and fallback_policy none. OPTIONAL axes may use direct-specialist only when fallback_policy is explicitly direct-specialist. A direct fallback never satisfies a REQUIRED axis.

Every applicable REQUIRED axis must declare `executor_separation` as `distinct-native-executor`. Reuse across REQUIRED axes invalidates the record, including reuse on earlier attempts. Retries on one axis may retain the same native ID. Distinct sessions may run the same model. Sharing with another applicable axis blocks completion whenever either axis requires separation. Two OPTIONAL axes can permit sequential reuse by both declaring `same-executor-allowed`.

For a complete-eligible structure, every applicable axis has an explicit result row. Every applicable REQUIRED axis needs a complete result whose latest attempt has a recognized adapter, native executor identity, trace evidence digest, and output digest. Unknown applicability or adapter status blocks. Missing required capability is blocked; missing trace or output evidence is partial. An OPTIONAL axis may be explicitly not-run only with a reason, and may use a direct-specialist route only when that fallback was frozen in the axis plan. An omitted applicable optional result or an attempted partial optional result prevents aggregate completion. Optional direct work never supplies required coverage.

The domain collector or ledger remains authoritative for attempt history and deduplication. This contract describes evidence references and does not store, merge, or deduplicate authoritative findings.

Run the standard-library validator:

~~~text
python scripts/validate_orchestration_evidence.py evidence.json
~~~

Exit 0 means structurally complete-eligible only. Exit 2 means a valid planned, partial, or blocked record; exit 1 means invalid. The validator always reports host_execution_verified as false. Only the active host adapter and an independent trace check can establish that a referenced native session and trace actually existed. A structurally valid sidecar alone never proves execution, independence, or domain correctness.

Direct single-domain specialist calls do not require this sidecar or its validator. Security audit, code review, and contribution audit may use it when a domain owner composes multiple axes; each owner retains its existing direct behavior and authoritative ledger. Composed callers adopt it without changing dynamic-workflow or handoff v1/v2 schemas.
