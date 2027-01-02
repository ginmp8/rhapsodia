# UI Interaction Accessibility Contract

This is the direct standalone and composed-axis handoff for
`ui-interaction-accessibility`. It defines a bounded interaction output, not an
orchestration plan or review.

## Invocation modes

- **Direct standalone:** called directly for focused interaction-accessibility
  work; may implement changes within the authorized write scope and returns the
  handoff below.
- **Composed axis:** called by `ui-authoring` as the read-only
  `interaction-accessibility` axis. It must not edit files and returns only a
  read-only design/evidence handoff. Exactly one single writer
  (ui-authoring/Magia) applies changes after read-only axis evidence; visual
  validation runs post-writer.

## Inputs and frozen identity

Require repository, immutable base, candidate head, diff identity, affected
surface or route, write scope, requirement source, applicable states,
keyboard/dialog/filter flows, motion applicability, responsive targets, and
acceptance signals. Record unavailable identity or capability as `unknown` or
`not-run`; never invent it. Resolve material ambiguity before editing.

## Ownership

Own accessible interaction, keyboard/focus/traversal/Escape/focus restoration,
deterministic loading/empty/error/retry/populated states, retry with no stale
success on failure, motion and reduced-motion behavior, responsive
interaction, and rendered interaction evidence. Do not redesign surface style,
layout, design tokens, or global theme; route those to `ui-surface-design`. Do
not own visual perceptual review (`perceptual-validation`), generic backend/API
work, architecture-only decisions, branding, or independent review (Code
Review, Code Standards Review, PR Spec Delta Review). Never self-approve.

## Interaction and state rules

1. Provide semantic structure, accessible names, visible focus, logical
   traversal, keyboard activation, Escape dismissal, and focus restoration
   where applicable.
2. Make loading, empty, error, retry, and populated states deterministic.
   Observe retry reaching populated and verify failure never leaves stale
   success content visible.
3. Under reduced motion, suppress nonessential motion while preserving similar
   usable task completion; keep default meaningful transitions where applicable.
4. Choose responsive interaction targets from actual product or host
   constraints and record the viewport actually exercised.
5. Record only runtime-observed interaction as rendered evidence. Source
   inspection and unrelated green tests cannot prove keyboard execution. If no
   browser/runtime is available, mark checks `not-run` and block affected
   claims. In composed axis mode perform only read-only inspection/evidence and
   never edit files.

## Result handoff

Return fields: `skill` (`ui-interaction-accessibility`), frozen
repository/base/head/diff and requirement identity, write scope, actual changed
files (direct standalone) or read-only proposed changes (composed axis),
accessible interaction/focus results, deterministic state and retry
observations, motion/reduced-motion results, responsive interaction
observations, rendered evidence status per check (`pass`, `fail`, `not-run`),
explicit `actual` vs `unknown` list, gaps, and next action. Direct standalone
output is single-context evidence; composed axis output is read-only handoff
evidence; neither establishes other axes, independent review, or host-native
worker execution.

## Stop conditions

Stop as `blocked` when target surface, frozen identity, write scope, or
authorization is unresolved; browser/runtime or write permission is unavailable
for affected claims; or requested work needs unauthorized style/token redesign,
dependencies, persistence, external services, or ownership outside this axis.
Stop as `partial` when only part of the bounded interaction could be exercised.
Never substitute static inspection, screenshots, or unrelated tests for rendered
interaction evidence or claim review approval.
