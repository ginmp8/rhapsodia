# Changelog

## [0.2.0] - 2027-01-01

### Changed
- Promoted `ui-authoring` into the single frontend UI authoring entry with a
  direct single-axis mode and a composed multi-axis mode. Direct authoring keeps
  its existing construction, state, accessibility, evidence, and handoff
  contract without a plan, sidecar, or worker claim.
- Added a thin composed-mode orchestrator over the canonical axis registry:
  `surface-design` -> `ui-surface-design`, `interaction-accessibility` ->
  `ui-interaction-accessibility`, and `visual-validation` ->
  `perceptual-validation`. Applicable REQUIRED axes require
  `distinct-native-executor` and `fallback_policy=none`; missing capability or
  evidence is `blocked`/`partial`, optional direct fallback needs explicit
  authorization and never satisfies REQUIRED coverage, and only one writer
  stage mutates shared files.
- Added deterministic stdlib helper `scripts/ui_orchestration_contract.py` with
  `route`, `plan`, and `assemble-shared` subcommands. It reuses the shared
  `dynamic-workflow-plan/v1` and `orchestration-evidence/v1` validators by
  skill-relative path instead of defining competing schemas, rejects
  review/standards/spec ownership and self-approval including in objective
  text, requires explicit frozen scope/input/write_scope and at least two
  applicable axes for composed requests, enforces only `dynamic-workflow-plan/v1`
  sidecars and accepted-request binding for optional direct fallback, schedules
  visual validation only post-writer, returns structured
  `SHARED_VALIDATOR_UNAVAILABLE` errors, and always reports
  `host_execution_verified=false`, `review_owner="code-review"`, and
  `degraded_axes`.
- Added `references/ui-orchestration-contract.md`, orchestration activation
  cases, structural-only orchestration scenarios with every scenario record
  executed by tests, `SOURCE.md` concept-level provenance, and focused
  helper/CLI tests. Composed axis specialists return read-only design/evidence
  handoffs under the ui-authoring/Magia single writer. Independent frozen-diff
  review remains with Code Review, Code Standards Review, and PR Spec Delta
  Review.

### Migration from 0.1.0
- Simple one-axis UI work continues directly and must not create a worker plan
  or sidecar. For multi-axis UI work, select applicable axes from the registry,
  provide host-native workers with observed evidence, and validate composed
  evidence with `assemble-shared`. Structural fixtures do not prove live host,
  browser, or independent-review execution.

## [0.1.0] - 2026-12-31

- Initial release of the `ui-authoring` skill with a bounded direct-authoring activation surface, explicit non-use routing for independent review-only, architecture-only, pure branding, and backend work, pre-edit requirements, token preservation, responsive and deterministic state checks, accessible keyboard interaction, motion preference handling, evidence separation, frozen direct handoff, frozen planned semantic/activation scenarios, and static scenario-inventory tests.
