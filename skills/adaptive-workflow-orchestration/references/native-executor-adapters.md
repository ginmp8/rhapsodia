# Native executor adapter binding

## At a Glance

- **Purpose:** Define how a host adapter maps native execution evidence into the neutral orchestration-evidence/v1 fields.
- **Load when:** A composed plan needs to identify actual native worker sessions and trace records.
- **Decision impact:** Prevents role labels and synthetic IDs from being mistaken for native execution; unresolved adapters block required coverage.

## Contents

- Adapter fields
- Unknown or unavailable adapters
- Host-specific mapping boundary
- Observed native mappings

## Adapter fields

Before dispatch, record one `host_binding` per sidecar. Pin `host_id`, the versioned adapter contract in `adapter_ref`, and the capability snapshot in `capability_ref` and `capability_sha256`. Compute `binding_sha256` using the [canonical binding object](orchestration-evidence-v1.md#sidecar-and-plan-binding). Retain this pre-dispatch record for comparison. A second host uses a separate sidecar with the same neutral axis plan.

For each native attempt, copy `host_id`, `binding_sha256` and `adapter_ref` from the pin. Report `adapter_status` as recognized, unknown or unavailable. Preserve the host-issued worker or session ID in `native_executor_identity`, and hash the output evidence in `output_sha256`.

Record the observed trace location in `trace_evidence.ref` and the digest of the observed bytes in `trace_evidence.sha256`. Include `host_id`, `binding_sha256`, `attempt_id`, `input_sha256`, `native_executor_identity` and `output_sha256` in that same object. Check those values against the actual observation and the retained plan. Each REQUIRED retry needs a fresh attempt ID and trace digest, even on the same native session.

A skill name, role label, model name, planned worker slot, or coordinator-generated identifier is not native executor identity. The adapter must preserve the exact native ID and provide a trace that can be checked against it.

## Unknown or unavailable adapters

When adapter status is unknown or unavailable, a REQUIRED axis is blocked. A missing trace or output digest cannot be promoted to complete. The structural validator compares supplied fields and recomputes the plan-related bindings. It never fetches capability or trace bytes, authenticates sessions, or proves when a binding was created.

The mappings below have been exercised on a synthetic local review only. Do not infer support for another version or host from a skill profile, manifest, or structurally valid sidecar.

## Host-specific mapping boundary

Keep native product syntax and command/API names here, not in portable skill bodies or the versioned neutral schema. A future adapter section should identify its source/version, the native field mapped to each neutral field, trace retrieval and hashing rules, failure behavior, and a frozen runtime test receipt. If any identity or trace cannot be observed, report unknown or unavailable rather than synthesizing a value.


## Observed native mappings

A local synthetic code-review acceptance witness exercised Codex CLI 0.180.0
and GitHub Copilot CLI 1.0.129 with the same frozen input. Direct calls produced
findings with zero native starts. Composed calls dispatched two distinct native
workers before the first wait, returned both specialist results, and independently
validated the host-bound sidecars as structural complete-eligible. Replaying the
first host's traces in the second host's binding, and reusing the same required
executor for both axes, were rejected. This is scoped evidence, not a guarantee
for other product versions, domains or configurations. Some Copilot worker-side
hash and Git checks remained unavailable; the independent observer verified the
fixture and observed event linkage separately.

| Host | Native executor identity and parent link | Trace and output digest |
| --- | --- | --- |
| Codex CLI | The parent execution event `collab_tool_call` with tool `spawn_agent` supplies `receiver_thread_ids`. The corresponding child record has `session_meta.payload.id`, `source.subagent.thread_spawn.parent_thread_id` and `agent_path`. Check `task_complete` in that child. | Hash the exact child JSONL bytes and the final assistant `output_text` UTF-8 bytes. A parent wait-all event may have an empty receiver list; the independent child completion evidence is still required. |
| GitHub Copilot CLI | Match `session.start.data.sessionId` and the final result's `sessionId` and exit code. Link each `task` tool-call ID to `subagent.started`/`subagent.completed`, the generated native `agent_id`, and the matching `read_agent` call. | Hash the ordered selected task/read-agent event lines and output strings according to the observer's documented digest rule; hash the exact read-agent result content separately. |

Use the optional, local standard-library observer
`scripts/observe_native_execution.py` on explicitly supplied, authorized JSONL
files. It does not discover or upload logs. Use an explicit mapping from host
agent paths or display names to neutral planned axes, and require the expected
worker count. For example, two-axis composed review can supply:

~~~text
python scripts/observe_native_execution.py --host codex --mode composed --parent PARENT_JSONL --child CHILD_A_JSONL --child CHILD_B_JSONL --input-sha256 PINNED_SHA256 --expected-workers 2 --axis-map-json '{"/root/standards":"standards","/root/spec":"spec"}'
~~~

When a Codex CLI dispatch JSONL has `thread.started` and collaboration dispatch/wait
events but no `session_meta`, pass the separately captured rollout JSONL with
`--parent-session PARENT_ROLLOUT_JSONL`. That file must contain exactly one
`session_meta` as its first record, with `payload.id` exactly matching the CLI
parent thread ID. Keep `--parent` bound to the dispatch/wait trace and each
`--child` bound to its own child trace. The report retains the full raw digest
and reference for each parent file in separate fields; it does not emit rollout
payloads or claim cryptographic authenticity. The optional argument is Codex
only; legacy inline parent metadata and prior direct observations remain valid.

A Copilot composed observation accepts an explicit parent JSONL, no child-file
arguments, and a mapping of the actual observed agent display names to the same
neutral axis IDs. A direct observation uses `--mode direct`, no axis mapping,
and must not claim required worker coverage. Refer to the observer's `--help`
for bounded input parameters. An observer report validates supplied event
linkages and hashes, not cryptographic authenticity or epistemic independence;
verify the original host traces and the retained pre-dispatch plan separately.
Do not place raw traces, prompts, opaque content, or private paths in a skill
package or share them with another provider. Other harnesses remain unverified
until an equivalent observed adapter mapping and frozen test evidence exist.
