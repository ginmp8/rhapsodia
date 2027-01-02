# UI Orchestration Contract

## At a Glance

- **Purpose:** Define the UI Authoring axis registry, request selection, shared
  dynamic plan generation, sidecar guard, and degraded/review boundaries used
  by `ui-authoring` composed mode.
- **Load when:** Routing a frontend request between direct single-axis and
  composed multi-axis work, generating the shared dynamic plan, or validating
  composed evidence.
- **Decision impact:** Prevents direct work from claiming workers, prevents
  review/self-approval ownership, rejects forged or mismatched axis evidence,
  and reserves independent frozen-diff review for Code Review.
- **Do not load when:** Performing a simple direct one-axis edit or an
  independent review-only task.

## Contents

- [Axis Registry](#axis-registry)
- [Request Shape](#request-shape)
- [Routing Modes](#routing-modes)
- [Dynamic Plan Generation](#dynamic-plan-generation)
- [Shared Sidecar Assembly](#shared-sidecar-assembly)
- [Single-Writer and Scope Safety](#single-writer-and-scope-safety)
- [Review Boundary and Degraded Behavior](#review-boundary-and-degraded-behavior)

## Axis Registry

The helper uses exactly this canonical order and mapping. Any other axis id,
skill, or review/standards/spec owner is rejected.

| Order | Axis id | Specialist package | Owned output |
| --- | --- | --- | --- |
| 1 | `surface-design` | `ui-surface-design` | Component composition, layout/positioning, tokens/theme/design-system consistency, typography/spacing/color, responsive structure |
| 2 | `interaction-accessibility` | `ui-interaction-accessibility` | Accessible interaction, keyboard/focus/dialog/filter flows, deterministic states/retry, motion/reduced motion, rendered interaction evidence |
| 3 | `visual-validation` | `perceptual-validation` | Bounded comparable visual evidence only; independent review stays with Code Review |

The helper does not define a competing plan or sidecar schema. It loads the
shared `adaptive-workflow-orchestration` validators by skill-relative path and
calls their public `validate` and `validate_document` functions. If either
shared validator is unavailable or cannot load, the helper returns a structured
`SHARED_VALIDATOR_UNAVAILABLE` error (CLI exit `1`) with no traceback.

## Request Shape

`route` and `plan` accept a JSON object through `--request-json`:

- `axes` (required): non-empty array of registry axis ids or objects. An axis
  object may carry `axis_id` (or `axis`), `skill` (must match the registry),
  `applicability` (only `applicable` is accepted; `not-applicable` and
  `unknown` are rejected with `AXIS_APPLICABILITY`), `mode` (`REQUIRED` default,
  or `OPTIONAL`), `fallback_policy` (`none` default, or `direct-specialist`),
  and `fallback_authorized`.
- Composed requests (two or more applicable axes) require explicit frozen
  `scope` with non-empty string keys `repository`, `base`, `head`, and
  `diff_identity`, explicit `input_sha256` (64 lowercase hexadecimal
  characters), and explicit non-empty unique-string `write_scope`. Missing or
  malformed values are rejected with `SCOPE_REQUIRED`, `SCOPE_FIELDS`,
  `INPUT_DIGEST`, or `WRITE_SCOPE`; the helper never invents defaults. Direct
  single-axis requests may omit these optional fields.
- `request_id`, `objective`, and `max_items` are optional deterministic plan
  inputs; `max_items` must be a positive integer. Free-text intent fields
  (`request_type`, `intent`, `purpose`, `task_type`, `mode`, `objective`, `goal`,
  `summary`, `description`, `task`) declaring explicit review or self-approval
  intent are rejected with `REVIEW_OWNERSHIP`. This includes UI/UX or UX/UI
  review and frontend, interface, design, usability, interaction, layout,
  accessibility, visual, or code review phrases; independent review with
  intervening modifiers; imperative review objectives such as "Review the
  checkout UI" or "Please review this page"; and verb-led
  perform/run/conduct/do/execute review requests, as well as self-review,
  self-approval, review-only, review-and-approve, and review/standards/spec
  axis or owner phrasings. Ordinary bounded visual-validation objectives,
  neutral references such as implementing completed review findings or
  feedback, and negated review instructions remain valid.
- Optional direct fallback requires explicit authorization through the request
  field `optional_direct_fallback` or `authorization.optional_direct_fallback`,
  or per-axis `fallback_authorized`. REQUIRED axes never accept
  `direct-specialist` fallback.
- Empty, duplicate, unknown, or review/standards/spec-owned axes are rejected.
  Requests declaring review intent, self-approval, or a review owner are
  rejected with a review-ownership error.

## Routing Modes

`route` canonicalizes selected axes into registry order and returns:

- `direct-single-axis` for exactly one applicable axis, with
  `worker_required=false`, `plan_required=false`, `sidecar_required=false`,
  and `composed_coverage=false`. No worker, plan, or sidecar claim is emitted.
- `composed-native` for two or more applicable axes, with
  `worker_required=true`, `plan_required=true`, `sidecar_required=true`,
  `composed_coverage=true`, canonical axes, and `required_axes`.

## Dynamic Plan Generation

`plan` returns a validated shared `dynamic-workflow-plan/v1` object for
`composed-native` requests. It validates the generated plan with the shared
`validate_dynamic_workflow.validate` before emitting it and fails nonzero on
invalid output. The plan fixes:

- objective, authority owner `ui-authoring`, and explicit non-empty
  `write_scope`;
- finite coverage with `max_items` and static enumeration;
- a read-only parallel `design-evidence` stage whose `work_source`, `read_set`,
  and `max_parallel` cover only applicable non-visual analysis axes
  (`surface-design`, `interaction-accessibility`); `visual-validation` is
  excluded from pre-writer design work and runs only in the post-writer verify
  stage;
- one serial mutating `writer` stage depending on `design-evidence`, a
  read-only `visual-validation` verify stage when that axis is applicable and
  depending on the writer, and a read-only `synthesis` stage depending on the
  writer and applicable verification;
- finite budgets with `max_parallel <= max_workers <= max_total_agents`,
  verification with deterministic-first oracle priority,
  `independent_critic=false`, `same_model_independence_claim=false`, and
  `unverified_claim_policy="mark-unverified"`;
- required capabilities `read-context`, `invoke-specialist-agent`, and
  `isolated-context`, optional `parallelize-independent-work`, termination that
  stops on budget exhaustion, and evidence identities.

For a direct-single-axis request, `plan` emits an explicit direct-only object
with `plan=null`, `worker_required=false`, `plan_required=false`,
`sidecar_required=false`, and `composed_coverage=false`; it never produces a
worker plan or sidecar.

## Shared Sidecar Assembly

`assemble-shared` parses a JSON sidecar, calls shared
`validate_orchestration_evidence.validate_document`, then applies the UI
guard:

- `workflow_plan.contract` must equal `dynamic-workflow-plan/v1`; legacy or
  other plan contracts fail with `WORKFLOW_PLAN_CONTRACT`;
- `domain_ledger.owner_skill` must be `ui-authoring`;
- every axis id and skill must match the three-axis registry, with no
  duplicates; all declared UI axes must have `applicability == applicable`
  (`AXIS_APPLICABILITY` otherwise), and at least two axes must be applicable
  (`AXIS_COUNT`) for composed coverage;
- each axis `scope` must be a non-empty object with non-empty string keys
  `repository`, `base`, `head`, and `diff_identity` (`SCOPE_REQUIRED`
  otherwise), and all axes must share one frozen scope and `input_sha256` by
  canonical JSON equality, with clear `SCOPE_MISMATCH` and `INPUT_MISMATCH`
  errors;
- any review, standards, spec, or code-review skill or axis id is rejected with
  a `REVIEW_OWNERSHIP` error.

Optional direct-specialist fallback is bound to an accepted request. Pass
`assemble-shared --request-json <ACCEPTED_REQUEST_JSON>` (or
`assemble_shared(sidecar, accepted_request=...)`) whenever any sidecar axis has
`fallback_policy == "direct-specialist"`:

- without an accepted request, such fallback axes fail with
  `FALLBACK_AUTHORIZATION_UNBOUND`;
- the accepted request is evaluated by the request evaluator and must route to
  `composed-native`;
- sidecar axes must match the accepted request applicable axis declarations on
  `axis_id`, `skill`, `mode`, `fallback_policy`, `scope`, and `input_sha256`
  with no missing or extra axes (`REQUEST_MISMATCH`);
- each direct-specialist fallback axis must be `OPTIONAL` with
  `fallback_policy="direct-specialist"` and `fallback_authorized=true` in the
  accepted request (`FALLBACK_UNAUTHORIZED` otherwise).

Guard errors make validation fail and structural outcome `invalid`. Otherwise
shared `validation_status`, `structural_outcome`, `complete_eligible`,
`errors`, and `reasons` are preserved. Every result reports
`host_execution_verified=false`, `review_owner="code-review"`, and
`degraded_axes` listing optional direct fallback axes; no receipt or trace is
synthesized.

CLI exit codes: `0` success or `complete-eligible`; `1` invalid or rejected;
`2` valid planned/partial/blocked result or CLI input error.

## Single-Writer and Scope Safety

Composed axis specialists (`ui-surface-design`,
`ui-interaction-accessibility`) invoked as `ui-authoring` axes are read-only
design/evidence workers and must not edit files. Exactly one single writer is
ui-authoring/Magia, which applies changes in the serial writer stage after
read-only axis evidence; `visual-validation` runs only post-writer. All axes
share one frozen scope and input digest; mismatched or missing frozen identity
is rejected rather than repaired. Optional direct-specialist fallback must be
explicitly authorized and bound to the accepted request, is labeled in
`degraded_axes`, and never counts as REQUIRED coverage.

## Review Boundary and Degraded Behavior

Independent frozen-diff review routes only to Code Review, Code Standards
Review, or PR Spec Delta Review. `ui-authoring` never creates a UI-review entry,
self-approves, or claims review authority. Missing native capability, worker,
trace, or provenance yields `blocked` or `partial`, never fabricated coverage.
A planned sidecar is not execution evidence, and structural validation never
proves live host execution, browser rendering, or domain correctness.
