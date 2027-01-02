---
name: ui-interaction-accessibility
description: Direct standalone interaction-accessibility specialist for accessible frontend interaction, keyboard/focus/dialog/filter flows, deterministic loading/empty/error/retry/populated states, motion and reduced motion, responsive interaction, and rendered interaction evidence. Use directly or as the interaction-accessibility axis; not for surface or token redesign, visual perceptual review, generic backend work, or independent code review.
---

# UI Interaction Accessibility

## Mission and boundaries

Own the bounded interaction-accessibility axis: accessible interaction,
keyboard/focus/traversal/Escape/focus restoration, deterministic loading,
empty, error, retry and populated states with no stale success, motion and
reduced-motion behavior, responsive interaction, and rendered interaction
evidence. This specialist is directly callable in a single context with zero
orchestrator or worker dependency. It never orchestrates other contexts and
never requires a host adapter or shared plan.

Use for focused accessible interaction, state, and motion work. Do not own
surface composition, layout, design-token or global theme redesign
(`ui-surface-design`), comparable visual perceptual review
(`perceptual-validation`), generic backend/API work, architecture-only
decisions, pure branding, or independent frozen-diff code review (Code Review,
Code Standards Review, PR Spec Delta Review). Mago/Magia own planning and
bounded repository implementation. Never self-approve or create a review entry.

## Invocation modes

- **Direct standalone:** invoked directly for focused interaction-accessibility
  work; may implement changes within the authorized write scope and return the
  handoff below.
- **Composed axis:** invoked by `ui-authoring` as the
  `interaction-accessibility` axis; it is a read-only design/evidence worker and
  must not edit files. Exactly one single writer (ui-authoring/Magia) applies
  changes after read-only axis evidence; visual validation runs post-writer.

## Workflow

1. **Freeze the input.** Confirm repository identity, base/candidate/diff
   identity, affected surface, write scope, requirement source, applicable
   states, keyboard interaction flows, motion applicability, responsive
   targets, and acceptance signals. Resolve material ambiguity before editing.
2. **Inspect only needed behavior.** Read the relevant components, event and
   focus handling, state transitions, and existing tests. Preserve existing
   theme, tokens, and unrelated behavior; make no style or token redesign.
3. **Define semantic accessible interaction.** In direct standalone mode
   implement applicable keyboard filter or dialog flows with accessible names,
   visible focus, logical traversal, activation, Escape dismissal, and focus
   restoration. Keep applicable loading, empty, error, retry, and populated
   states deterministic; retry must reach populated and failure must never leave
   stale success. In composed axis mode return a read-only plan and never edit
   files.
4. **Handle motion honestly.** Support default motion and reduced-motion
   preference when motion is applicable; suppress nonessential motion under
   reduced motion while preserving equivalent usable completion.
5. **Obtain rendered interaction evidence.** Exercise states and interactions
   in an available browser or runtime and record observed viewport, input mode,
   action, expected result, and observed result. In composed axis mode restrict
   activity to read-only evidence and never edit files. If browser/runtime or
   write permission is unavailable, mark affected checks `not-run`, block
   affected claims, and never substitute static inspection or unrelated passing
   tests.
6. **Hand off independently useful output.** Return the contract below; if
   invoked as a composed axis by `ui-authoring`, keep this result read-only and
   separate from other axes and never claim review, orchestration, or
   unavailable execution.

## Output contract

Return `skill="ui-interaction-accessibility"`, frozen repository/base/candidate/
diff and requirement identity, write scope, actual changed files, accessible
interaction and focus behavior, deterministic state coverage, retry and
stale-success observations, motion/reduced-motion behavior, responsive
interaction observations, rendered evidence actually executed or `not-run` with
missing capability, explicit actual vs unknown status, gaps, and next action.
Keep source inspection, planned checks, and rendered evidence separate; never
claim approval or execution that did not occur.

## Stop conditions

Stop and report blocked when target surface, authorization, frozen identity, or
write scope is unresolved; browser/runtime capability or write permission is
unavailable for affected claims; required behavior conflicts with accessible
interaction or deterministic-state acceptance; or work needs unauthorized
dependencies, external services, persistence, style/token redesign, or
ownership outside interaction-accessibility. Never fabricate rendered evidence
or claim full activation success from static inspection.

## Host portability

The workflow uses ordinary file inspection, available browser/runtime
capability, and current agent editing tools. No host-specific adapter, vendor
delegation syntax, or orchestrator is required; missing capabilities degrade
explicitly to `not-run` and blocked claims.

## Resources

- [Interaction accessibility contract](references/ui-interaction-accessibility-contract.md)
- [Activation scenarios](evals/activation-scenarios.json)
- [Specialist contract test](tests/test_specialist_contract.py)
- [Source provenance](SOURCE.md), [VERSION](VERSION), [CHANGELOG.md](CHANGELOG.md)
