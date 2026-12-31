# Code Review Orchestration Contract v1

Contract id: `code-review-orchestration/v1`. This reference defines the host-neutral
plan, capability gate, receipt, and legacy compatibility used by `code-review`.

## Summary

**Purpose:** Define the host-neutral code-review orchestration contract for composed reviews.
**Load when:** Orchestrating a composed code review, validating receipts, or assembling a shared sidecar.
**Decision impact:** Determines whether required Standards and Spec coverage is structurally valid.

## Contents

- Predeclared axes
- Capability discovery (orchestrator only)
- Receipt v1
- Assembly and legacy compatibility
- Canonical shared sidecar assembly

## Predeclared axes

| Axis | Specialist | Required | Report section | Owned result |
|---|---|---|---|---|
| `standards` | `code-standards-review` | yes | Standards | Documented standards findings and advisory smells |
| `spec` | `pr-spec-delta-review` | yes | Spec | Requirement delta against supplied original text |

The logical plan is always this order and shape, independent of host:
`{"contract_version":"code-review-orchestration/v1","scope":{...},"input_digest":"sha256:...","axes":[...]}`.
`scope` requires non-empty `repository`, `base`, `head`, `diff_identity`; included
optional keys are preserved in the canonical digest. Capability never enters the plan.
Before dispatch, receipt validation, or assembly, recompute the canonical digest and
axes from the pinned scope: reject forged or malformed digests, changed/missing scope
fields, unpinned scope keys, or altered axis requirements.

## Capability discovery (orchestrator only)

Query the host's actual native facility. Record a host-neutral object:
`{"host":"<host id>","adapter":"<discovered id>","supports_independent_contexts":true|false|"unknown","observed":true|false,"evidence":"<host trace pointer>"}`.
Dispatch is `ready` only when `host`, `adapter`, and `evidence` are identified and
non-empty, `observed` is `true`, and independent contexts are truly supported.
Unobserved/static adapter metadata, inference, or filename checks are insufficient.
Otherwise dispatch is `blocked`; optional direct standalone specialist calls are
allowed only with an explicit plan or request permission (default false), and always
set `satisfies_required_coverage=false`.

## Receipt v1

Each dispatched axis returns a distinct object:

```json
{
  "receipt_version": 1,
  "orchestrator_skill": "code-review",
  "axis": "standards",
  "specialist_skill": "code-standards-review",
  "scope": {"repository": "repo", "base": "sha", "head": "sha", "diff_identity": "sha256:..."},
  "input_digest": "sha256:...",
  "context": {
    "kind": "host-native-independent",
    "host": "actual-host",
    "adapter": "host-discovered-adapter",
    "observed": true,
    "session_id": "actual-session",
    "trace_id": "actual-trace",
    "trace_digest": "sha256:..."
  },
  "result": {
    "status": "complete",
    "report": "bounded report reference",
    "observed": true,
    "evidence": "host result trace pointer"
  }
}
```

Required: exact `receipt_version=1`, orchestrator/axis/specialist match, scope and
digest equal the plan, `context.kind=host-native-independent`, non-empty `host`,
`adapter`, `session_id`, `trace_id`, and canonical `trace_digest` (observed trace
only), `context.observed=true`, valid result status (`complete`, `partial`, `blocked`,
`unverified`), non-empty result report/evidence, and `result.observed=true`. Every
receipt must match the pinned observed capability `host` and `adapter`; replay across
hosts never satisfies coverage. Context identity must be distinct across receipts:
sharing any session id, trace id, or trace digest invalidates independence. Only
`result.status=complete` covers an axis. Logical scenario identity (axis, specialist
skill, pinned scope and input digest) is tracked separately from execution-attempt
identity (context trace/session) and excludes result status and report wording.
Retries of the same pinned scenario are distinct attempts and remain valid even when
their report wording or status differs; a repeated scenario key is marked
`semantic_duplicate_of` without being conflated with context replay or dropping
contradictory evidence. Coverage remains status-dependent per actual host, and finding
collection stays with the owning collector rather than this semantic key.

## Assembly and legacy compatibility

`complete` needs two valid receipts matching the pinned capability host/adapter with
distinct execution contexts covering both axes and complete results; some valid
coverage gives `partial`; no coverage or unavailable capability gives `blocked`.
Invalid, cross-host, or duplicate-context receipts never count. Reports expose
per-host coverage, per-axis semantic units, and `runtime_authenticity=not-established`
(structural validation is not runtime proof). Legacy `code-review` reports and v0
receipts containing skill/scope/result remain
readable as `legacy_non_independent`; they never satisfy required coverage. Keep
receipts owned by `bug-security-hunter` and deterministic history/dedup bundles
owned by `deterministic-pr-audit` unchanged and link them by reference.

## Canonical shared sidecar assembly

Composed reviews use the canonical shared command:

`python3 scripts/orchestrator_contract.py assemble-shared --sidecar-json <JSON>`

It loads `../adaptive-workflow-orchestration/scripts/validate_orchestration_evidence.py`
by skill-relative path via stdlib import and calls its public `validate_document`.
It then enforces the code-review axis contract: exactly the applicable REQUIRED
`standards`→`code-standards-review` and `spec`→`pr-spec-delta-review` axes with
`distinct-native-executor` and `fallback_policy=none`, sharing one frozen scope
and input digest. Wrong axis/skill pairs or drifting scope/input are rejected as
invalid. The command propagates the shared structural outcome (`invalid`,
`partial`, `blocked`, or `complete-eligible`) and always reports
`host_execution_verified=false`; validation is structural only and synthesizes no
receipt or trace evidence. Standalone specialists require no orchestrator,
sidecar, or shared contract import. The older `assemble` subcommand remains
explicitly legacy `code-review-orchestration/v1` compatibility; its reports and
direct/standalone output never satisfy shared required coverage. A composed
package imports `workflow-orchestration.orchestration-evidence` v1 in
`contracts/integration-manifest.json`.
