# Changelog

## [0.1.0] - 2026-12-30

### Added
- Extracted the Standards axis from `code-review` into a directly callable,
  zero-worker-dependency specialist with a frozen-scope contract, documented-rule
  priority, advisory smell ownership, and bounded evidence handoff.
- Owns the canonical maintainability smell baseline moved from `code-review`;
  keeps the old path as a compatibility pointer.
- Explicitly preserves boundaries with `pr-spec-delta-review`,
  `audit-spec-implementation`, `deterministic-pr-audit`, security owners, and Magia.
