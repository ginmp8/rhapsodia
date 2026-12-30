# Native executor adapter binding

## At a Glance

- **Purpose:** Define how a host adapter maps native execution evidence into the neutral orchestration-evidence/v1 fields.
- **Load when:** A composed plan needs to identify actual native worker sessions and trace records.
- **Decision impact:** Prevents role labels and synthetic IDs from being mistaken for native execution; unresolved adapters block required coverage.

## Contents

- Adapter fields
- Unknown or unavailable adapters
- Host-specific mapping boundary

## Adapter fields

Before dispatch, record one `host_binding` per sidecar. Pin `host_id`, the versioned adapter contract in `adapter_ref`, and the capability snapshot in `capability_ref` and `capability_sha256`. Compute `binding_sha256` using the [canonical binding object](orchestration-evidence-v1.md#sidecar-and-plan-binding). Retain this pre-dispatch record for comparison. A second host uses a separate sidecar with the same neutral axis plan.

For each native attempt, copy `host_id`, `binding_sha256` and `adapter_ref` from the pin. Report `adapter_status` as recognized, unknown or unavailable. Preserve the host-issued worker or session ID in `native_executor_identity`, and hash the output evidence in `output_sha256`.

Record the observed trace location in `trace_evidence.ref` and the digest of the observed bytes in `trace_evidence.sha256`. Include `host_id`, `binding_sha256`, `attempt_id`, `input_sha256`, `native_executor_identity` and `output_sha256` in that same object. Check those values against the actual observation and the retained plan. Each REQUIRED retry needs a fresh attempt ID and trace digest, even on the same native session.

A skill name, role label, model name, planned worker slot, or coordinator-generated identifier is not native executor identity. The adapter must preserve the exact native ID and provide a trace that can be checked against it.

## Unknown or unavailable adapters

When adapter status is unknown or unavailable, a REQUIRED axis is blocked. A missing trace or output digest cannot be promoted to complete. The structural validator compares supplied fields and recomputes the plan-related bindings. It never fetches capability or trace bytes, authenticates sessions, or proves when a binding was created.

This candidate has no independently validated host adapter mapping. Product-specific mappings and host examples belong in this adapter document after their source and runtime behavior are verified. Do not infer support from a skill profile, manifest, or structurally valid sidecar.

## Host-specific mapping boundary

Keep native product syntax and command/API names here, not in portable skill bodies or the versioned neutral schema. A future adapter section should identify its source/version, the native field mapped to each neutral field, trace retrieval and hashing rules, failure behavior, and a frozen runtime test receipt. If any identity or trace cannot be observed, report unknown or unavailable rather than synthesizing a value.
