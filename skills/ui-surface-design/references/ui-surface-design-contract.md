# UI Surface Design Contract

This is the direct standalone and composed-axis handoff for
`ui-surface-design`. It defines a bounded surface output, not an orchestration
plan or review.

## Invocation modes

- **Direct standalone:** called directly for focused surface-design work; may
  implement changes within the authorized write scope and returns the handoff
  below.
- **Composed axis:** called by `ui-authoring` as the read-only `surface-design`
  axis. It must not edit files and returns only a read-only design/evidence
  handoff. Exactly one single writer (ui-authoring/Magia) applies changes after
  read-only axis evidence; visual validation runs post-writer.

## Inputs and frozen identity

Require repository, immutable base, candidate head, diff identity, affected
surface or route, write scope, requirement source, existing token/theme/
component conventions, responsive targets, and acceptance signals. Record any
unavailable identity as `unknown`; never invent it. Material ambiguity in
target surface or authorization blocks editing.

## Ownership

Own component composition, layout and positioning, design tokens and
design-system consistency, typography, spacing, color, and responsive
structure. Preserve repository tokens and conventions. Do not make
unauthorized palette, font, library, global theme, fixed-style, dependency, or
external-service changes. Do not own interaction/accessibility/motion behavior,
perceptual visual review, generic backend/API work, architecture-only
decisions, branding, or independent review; route those to their existing
owners.

## Surface rules

1. Reuse existing components, tokens, theme controls, and spacing before
   adding anything.
2. Choose responsive targets from actual product or host constraints and
   record the viewport actually checked. Unrendered checks are `not-run`.
3. Keep component boundaries and layout structure minimal and coherent; do not
   hide required content or controls at narrow targets.
4. Separate layout facts observed in source or runtime from subjective visual
   quality, which requires comparable visual review by its owner.
5. State every deliberate visual change and unchanged token/convention
   boundary. In composed axis mode return a read-only plan instead of editing
   files.

## Result handoff

Return fields: `skill` (`ui-surface-design`), frozen repository/base/head/diff
and requirement identity, write scope, actual changed files (direct standalone)
or read-only proposed changes (composed axis), tokens and conventions preserved,
layout/composition/responsive decisions, rendered or static observations with
status, `actual` vs `unknown` list, `not-run` items with reasons, gaps, and
next action. Direct standalone output is single-context evidence; composed axis
output is read-only handoff evidence; neither establishes independent review,
other axes, or host-native worker execution.

## Stop conditions

Stop as `blocked` when target surface, frozen identity, write scope, or
authorization is unresolved; required files cannot be read; or requested work
needs unauthorized token/theme/style/dependency changes, persistence, external
services, or ownership outside surface design. Stop as `partial` when only part
of the bounded surface could be inspected or changed. Never claim review,
approval, or rendered evidence that did not occur.
