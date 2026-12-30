# Changelog

## [0.1.0] - 2026-12-30

### Added
- Standalone historical Git/PR integration evidence specialist with typed evidence bundle and receipt contracts.
- Deterministic stdlib validator for inclusive cutoff, repository+SHA and event deduplication, fail-closed conflicts, explicit unknown states, pinned parents/baselines and non-integration classification.
- Unit coverage for the one-second integration boundary, duplicate and contradictory records, missing evidence/worker receipts, whitespace-candidate limits and unsupported commit/deployment fields.

### Scope
- Evidence interpretation only; relies on the existing contribution-audit `collect.py` for local Git collection and never infers identity grading or deployment.
