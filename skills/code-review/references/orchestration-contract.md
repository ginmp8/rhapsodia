# Code Review Orchestration Contract v1

Contract id: `code-review-orchestration/v1`. This reference defines the host-neutral
plan, capability gate, receipt, and legacy compatibility used by `code-review`.

## Predeclared axes

| Axis | Specialist | Required | Report section | Owned result |
|---|---|---|---|---|
| `standards` | `code-standards-review` | yes | Standards | Documented standards findings and advisory smells |
| `spec` | `pr-spec-delta-review` | yes | Spec | Requirement delta against supplied original text |

The logical plan is always this order and shape, independent of host:
`{"contract_version":"code-review-orchestration/v1","scope":{...},"input_digest":"sha256:...","axes":[...]}`.
`scope` requires non-empty `repository`, `base`, `head`, `diff_identity`; included
optional keys are preserved in the canonical digest. Capability never enters the plan.

## Capability discovery (orchestrator only)

Query the host's actual native facility. Record a host-neutral object:
`{"adapter":"<discovered id>","supports_independent_contexts":true|false|"unknown","observed":true|false,"evidence":"<host trace pointer>"}`.
Dispatch is `ready` only when `observed` is `true` and independent contexts are
truly supported. Unobserved/static adapter metadata, inference, or filename checks
are insufficient. Otherwise dispatch is `blocked`; optional direct standalone
specialist calls are allowed but set `satisfies_required_coverage=false`.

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
    "adapter": "host-discovered-adapter",
    "observed": true,
    "session_id": "actual-session",
    "trace_id": "actual-trace"
  },
  "result": {"status": "complete", "report": "bounded report reference"}
}
```

Required: exact `receipt_version=1`, orchestrator/axis/specialist match, scope and
digest equal the plan, `context.kind=host-native-independent`, `context.observed=true`,
non-empty adapter, at least one non-empty `session_id` or `trace_id`, valid result
status (`complete`, `partial`, `blocked`, `unverified`), and non-empty result report.
Context identity must be distinct across receipts: sharing any session id or trace
id invalidates independence. Only `result.status=complete` covers an axis.

## Assembly and legacy compatibility

`complete` needs two valid receipts with distinct contexts covering both axes and
complete results; some valid coverage gives `partial`; no coverage or unavailable
capability gives `blocked`. Invalid or duplicate-context receipts never count.
Legacy `code-review` reports and v0 receipts containing skill/scope/result remain
readable as `legacy_non_independent`; they never satisfy required coverage. Keep
receipts owned by `bug-security-hunter` and deterministic history/dedup bundles
owned by `deterministic-pr-audit` unchanged and link them by reference.
