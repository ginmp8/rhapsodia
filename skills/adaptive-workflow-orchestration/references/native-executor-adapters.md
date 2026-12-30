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

The core contract is host-neutral. An adapter maps native semantics to these fields:

- native_executor_identity: the host-issued identity for the actual worker/session or execution instance;
- adapter_ref: an immutable identifier for the adapter contract and version that interprets that identity;
- adapter_status: recognized, unknown, or unavailable;
- trace_evidence: a reference to observed host trace bytes plus their SHA-256;
- output_sha256: a digest of the worker output evidence.

A skill name, role label, model name, planned worker slot, or coordinator-generated identifier is not native executor identity. The adapter must preserve the exact native ID and provide a trace that can be checked against it.

## Unknown or unavailable adapters

When adapter status is unknown or unavailable, a REQUIRED axis is blocked. A missing trace or output digest cannot be promoted to complete. The structural validator checks only shape and digest relationships; it does not authenticate the adapter, executor identity, or trace bytes.

This candidate has no independently validated host adapter mapping. Product-specific mappings and host examples belong in this adapter document after their source and runtime behavior are verified. Do not infer support from a skill profile, manifest, or structurally valid sidecar.

## Host-specific mapping boundary

Keep native product syntax and command/API names here, not in portable skill bodies or the versioned neutral schema. A future adapter section should identify its source/version, the native field mapped to each neutral field, trace retrieval and hashing rules, failure behavior, and a frozen runtime test receipt. If any identity or trace cannot be observed, report unknown or unavailable rather than synthesizing a value.
