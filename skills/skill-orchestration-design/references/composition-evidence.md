# Composition Contracts and Evidence

## At a Glance

- **Purpose:** Bind the reusable package design to the existing RhapsodIA orchestration plan and evidence contracts.
- **Load when:** Specifying a composed route, required specialist dispatch, host capability, fallback, or execution claim.
- **Decision impact:** Keeps planning, axis pins, host binding, attempts, and native traces distinct; prevents structural checks or direct calls from being reported as required worker execution.

## Contract selection

| Need | Canonical contract or owner | Use |
|---|---|---|
| New runtime-adaptive work plan | `adaptive-workflow-orchestration` `dynamic-workflow-plan/v1` | Pin objective, authority, coverage, bounded stages, capabilities, budgets, termination, and identities. Use its `scripts/validate_dynamic_workflow.py`. |
| Composed specialist axis and host-attempt evidence | `adaptive-workflow-orchestration` `orchestration-evidence/v1` | Record applicability, mode, scope, direct/native route, host binding, attempts, traces, output status, and declared aggregate status. Use its `scripts/validate_orchestration_evidence.py`. |
| Existing `workflow-plan/v1` router | Existing compatibility contract | Preserve it unless an authorized, evidenced migration requires a change. Do not silently upgrade it. |
| Historical `workflow-plan/v2` | Existing compatibility only | Validate in its existing scope; do not create new checkpoint-promotion work under it. |
| Direct single-specialist call | Specialist’s existing contract | No orchestration sidecar or worker is required. Preserve this route. |

Use the installed shared contract and validator when available. Do not copy their schemas, implement a competing validator, or invent a ranking for status values. If a required shared capability is unavailable, mark that check unavailable and block or limit the affected composed claim.

## Freeze and bind identities

Before dispatch, pin the authorized task scope and immutable source identity, the accepted plan bytes and digest, and the ordered axis declarations and their digest. Each axis has a stable specialist, applicability, REQUIRED or OPTIONAL mode, bounded scope, input identity, logical task, executor separation, and fallback policy.

Keep these identities separate:

- **Source and plan pins:** identify what the workers were asked to inspect and the accepted workflow.
- **Axis-plan digest:** identifies the ordered, host-neutral axis declarations. Keep the ordered axes and digest identical across hosts.
- **Host binding:** identifies one observed host, adapter, and capability snapshot. Freeze a separate binding for each host.
- **Executor and attempt:** `native_executor_identity` identifies the actual native worker session; `attempt_id` identifies one attempt and changes on retry.
- **Trace and output:** bind observed trace and output digests to the host binding, input, attempt, executor, and exact scope.

Do not use a host binding as the source pin, an attempt ID as the logical task identity, or a plan hash as proof that execution occurred.

## Required and optional execution

- Every applicable REQUIRED axis uses `native-worker`, declares `distinct-native-executor`, and has `fallback_policy: none`. When safe, dispatch all required distinct workers before waiting on results.
- A direct-specialist call, inline answer, mock, shared executor across required axes, or planned-but-unexecuted worker does not satisfy REQUIRED execution.
- Only an OPTIONAL axis may use `direct-specialist`, and only when that fallback was explicitly authorized and frozen in its plan. Record the cause and label the axis and aggregate degraded in the domain report. Keep the shared sidecar `declared_status` within its canonical `planned`, `complete`, `partial`, or `blocked` values.
- Missing required capability before dispatch is `blocked`. A required attempt that fails or returns incomplete evidence makes the run `partial` unless another stop condition makes it `blocked`. Missing required trace or output prevents complete eligibility.
- Keep retries on one logical task with distinct attempts and fresh traces. Do not replay trace bytes across hosts, axes, or attempts.
- Keep all writes inside declared authority. Use serial ordering, disjoint write sets, a single writer, partitioning, or isolation to prevent conflicts.

## Validate and report honestly

The shared evidence validator checks structure and digest consistency. A complete-eligible result is not proof that the host issued a worker, that the referenced trace bytes exist, or that the work was independent or correct. Inspect the active host’s native execution evidence and verify it independently before claiming runtime completion.

Use the shared contract’s exact terminology: `dynamic-workflow-plan/v1` is a plan; `orchestration-evidence/v1` is a sidecar; `native-worker` and `direct-specialist` are routes; `host_binding`, `native_executor_identity`, `attempt_id`, and `trace_evidence` carry different identities. Keep a separate specialist-owned domain ledger or collector authoritative for its findings. Do not translate structural eligibility into domain correctness.
