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

This is an additive sidecar, not a new workflow runtime or a field added to an existing plan schema. The sidecar binds the accepted plan contract, reference, and SHA-256; the separate axis-plan SHA-256 binds the ordered axis declarations. Supported plan contracts are dynamic-workflow-plan/v1, workflow-plan/v1, and workflow-plan/v2. Existing handoff contracts transport or refer to this sidecar without being changed.

The axis-plan digest is SHA-256 of the UTF-8 canonical JSON encoding of the ordered axes array, using sorted object keys, compact separators, ensure_ascii false, and no non-finite numbers. The sidecar does not alter the accepted plan bytes.

The top-level fields are:

- contract: exactly orchestration-evidence/v1;
- workflow_plan: contract, ref, and sha256 for the accepted plan;
- domain_ledger: owner_skill and ref for the authoritative domain collector or ledger;
- axes and axis_plan_sha256: frozen pre-dispatch declarations and their canonical digest;
- axis_results: observed outcomes and attempt history;
- declared_status: planned, complete, partial, or blocked.

A planned record has no axis_results. Planning a required axis is not execution evidence.

## Axis and attempt fields

Every axis declaration pins:

- axis_id and applicability: applicable, not-applicable, or unknown;
- applicability_rationale, with applicability_evidence containing ref and sha256 for not-applicable;
- mode: REQUIRED or OPTIONAL;
- skill, scope, input_sha256, and logical_task_id;
- dedup_key_sha256, executor_separation, and fallback_policy.

Compute dedup_key_sha256 as SHA-256 of UTF-8 canonical JSON for the object containing exactly skill, scope, and input_sha256, with sorted object keys, compact separators, ensure_ascii false, and no non-finite numbers. Equal dedup keys identify equal skill/scope/input work. A different tuple that claims the same key is invalid. logical_task_id remains stable across retries; attempt_id is unique per attempt and is never the dedup key.

Each axis result references axis_id and logical_task_id and retains all attempts. Each attempt pins attempt_number, attempt_id, logical_task_id, dedup_key_sha256, route, native_executor_identity, adapter_ref, adapter_status, trace_evidence, output_status, and output_sha256. A native-worker attempt must identify an actual native executor through the adapter contract. A role label or coordinator-invented alias is not an executor identity.

## Completion and compatibility

Set mode before dispatch and include it in axis_plan_sha256. REQUIRED axes must use a native-worker route and fallback_policy none. OPTIONAL axes may use direct-specialist only when fallback_policy is explicitly direct-specialist. A direct fallback never satisfies a REQUIRED axis. When a dispatched axis sets executor_separation to distinct-native-executor, its native identity must not be shared with another applicable axis; same-executor-allowed permits sequential reuse.

For a complete-eligible structure, every applicable axis has an explicit result row. Every applicable REQUIRED axis needs a complete result whose latest attempt has a recognized adapter, native executor identity, trace evidence digest, and output digest. Unknown applicability or adapter status blocks. Missing required capability is blocked; missing trace or output evidence is partial. An OPTIONAL axis may be explicitly not-run only with a reason, and may use a direct-specialist route only when that fallback was frozen in the axis plan. An omitted applicable optional result or an attempted partial optional result prevents aggregate completion. Optional direct work never supplies required coverage.

The domain collector or ledger remains authoritative for attempt history and deduplication. This contract describes evidence references and does not store, merge, or deduplicate authoritative findings.

Run the standard-library validator:

~~~text
python scripts/validate_orchestration_evidence.py evidence.json
~~~

Exit 0 means structurally complete-eligible only. Exit 2 means a valid planned, partial, or blocked record; exit 1 means invalid. The validator always reports host_execution_verified as false. Only the active host adapter and an independent trace check can establish that a referenced native session and trace actually existed. A structurally valid sidecar alone never proves execution, independence, or domain correctness.

Direct single-domain specialist calls do not require this sidecar or its validator. Security audit, code review, and contribution audit may use it when a domain owner composes multiple axes; each owner retains its existing direct behavior and authoritative ledger. Composed callers adopt it without changing dynamic-workflow or handoff v1/v2 schemas.
