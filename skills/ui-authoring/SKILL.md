---
name: ui-authoring
description: Single frontend UI authoring entry for direct one-axis UI changes and composed multi-axis design, implementation, and visual validation. Use for UI construction, layout, design-system consistency, accessible interaction and states, responsive behavior, motion, and bounded orchestration evidence. Do not use for independent review-only work, review orchestration or self-approval, architecture-only decisions, generic backend/API work, or pure branding without a UI deliverable.
---

# UI Authoring

## Mission
Provide one frontend UI authoring entry. Simple one-axis work runs directly or through one standalone specialist with no plan, sidecar, or worker claim. Complex multi-axis work composes reusable standalone specialists as applicable REQUIRED axes using frozen shared contracts and honest blocked or partial outcomes. Independent review and self-approval are never owned here.

## Activation Boundary and Routing
Activate for direct UI construction/change or composed frontend work spanning two or more applicable axes. Do not activate for independent review-only work, frozen read-only review, review orchestration, self-approval, architecture-only decisions, generic backend/API work, UI analytics without UI construction, or pure branding with no UI deliverable. Preserve ownership: Mago/Magia own planning and bounded implementation, not independent review; Code Review owns combined independent frozen-diff review across Standards and Spec axes; Code Standards Review owns the Standards axis; PR Spec Delta Review owns the Spec axis; Perceptual Validation owns comparable subjective visual evidence only; Test Oracle Engineering owns objective behavior proof; Frontend AI Token Efficient owns frontend architecture and runtime validation where applicable. Route frozen-diff independent review to Code Review, Code Standards Review, or PR Spec Delta Review; never create a UI review entry, claim approval, or own review receipts.

## Axis Registry (canonical order)
1. `surface-design` -> `ui-surface-design`: component composition, layout and positioning, tokens/theme/design-system consistency, typography, spacing, color, and responsive structure.
2. `interaction-accessibility` -> `ui-interaction-accessibility`: accessible interaction, keyboard/focus/dialog/filter flows, deterministic loading, empty, error, retry and populated states, motion and reduced motion, responsive interaction, and rendered interaction evidence.
3. `visual-validation` -> `perceptual-validation`: bounded comparable visual evidence only; never a duplicate UI-review entry or self-approval.

Select only applicable axes from this exact registry. Never load irrelevant specialists.

## Modes
- **Direct single-axis:** one applicable axis. Author directly inline or call that standalone specialist directly. No dynamic plan, orchestration sidecar, or worker claim is required or allowed.
- **Composed multi-axis:** two or more applicable axes. Freeze a shared `dynamic-workflow-plan/v1` with `scripts/ui_orchestration_contract.py`, then use observed host-native delegation with one distinct native executor for each applicable REQUIRED axis (`distinct-native-executor`, `fallback_policy=none`). Composed axis workers return read-only design/evidence plans and must not edit files; the single writer is ui-authoring/Magia, which applies changes in the one serial writer stage. `visual-validation`/`perceptual-validation` runs only in the post-writer verify stage when applicable. Validate the shared `orchestration-evidence/v1` sidecar with `assemble-shared`. Missing native capability, worker, trace, or provenance yields `blocked` or `partial`, never fabricated coverage. An optional direct-specialist fallback is allowed only when explicitly authorized in the accepted request and frozen in the plan; `assemble-shared --request-json <ACCEPTED_REQUEST_JSON>` binds the sidecar to that accepted request, labels fallback axes degraded, and they never count as REQUIRED coverage. Synthesize separate axis evidence and keep independent frozen-diff review with Code Review, never self-approval.

## Workflow
1. Classify goal, frozen scope, affected surfaces, authorization, applicable axis ids, and acceptance signals; resolve material ambiguity before editing. Composed requests require an explicit frozen `scope` (`repository`, `base`, `head`, `diff_identity`), `input_sha256`, and non-empty `write_scope`.
2. Route with `scripts/ui_orchestration_contract.py route --request-json <JSON>`; reject empty, not-applicable/unknown, duplicate, unknown, or review/standards/spec-owned axes, review intent in objective, and self-approval requests.
3. For `composed-native`, run `plan` to build/validate the shared dynamic plan and keep `visual-validation` only in the post-writer verify stage; for direct single-axis work do not produce a worker plan or sidecar.
4. Execute honestly: direct work follows the construction contract; composed work dispatches native workers only from observed capability, treats composed axis workers as read-only, preserves frozen scope and input identity, and keeps one ui-authoring/Magia single writer stage.
5. Validate composed evidence with `assemble-shared` and pass `--request-json <ACCEPTED_REQUEST_JSON>` whenever an axis uses direct-specialist fallback; preserve shared invalid/partial/blocked/planned/complete-eligible semantics and always report `host_execution_verified=false`, `review_owner="code-review"`, and `degraded_axes`. Never synthesize receipts or traces.
6. Hand off separate actual, unknown, planned, structural-only, and unrun evidence; route independent review to its existing owner.

## Resources
- [Construction contract](references/ui-construction-contract.md)
- [Orchestration contract](references/ui-orchestration-contract.md)
- [Contract helper](scripts/ui_orchestration_contract.py)
- [Integration manifest](contracts/integration-manifest.json)
- [Activation scenarios](evals/activation-scenarios.json)
- [Orchestration scenarios](evals/orchestration-scenarios.json)
- [Scenario inventory test](tests/test_scenario_inventory.py)
- [Orchestration contract test](tests/test_ui_orchestration_contract.py)
- [Source provenance](SOURCE.md), [VERSION](VERSION), [CHANGELOG.md](CHANGELOG.md)

## Output Contract
Return route, canonical axes, frozen scope and identity, single writer/read-only boundaries, plan reference when composed, per-axis status and evidence separately, `host_execution_verified` (false for structural validation), `review_owner="code-review"`, degraded/fallback labels, actual vs unknown vs not-run items, unresolved gaps, and next action.

## Stop Conditions
Stop with blocked or partial when scope, authorization, target surface, or required inputs are unresolved; native worker capability or evidence is missing; a REQUIRED axis would use direct fallback; a review/self-approval or review-owned axis is requested; evidence is malformed or forged; or work needs unauthorized dependencies, theme changes, external services, or scope expansion. Never substitute static inspection for rendered evidence or claim worker, host, or review execution not observed.
