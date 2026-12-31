# Changelog

## [0.1.0] - 2026-12-30

### Added
- Standalone historical Git/PR integration evidence specialist with typed evidence bundle and receipt contracts.
- Deterministic stdlib validator for inclusive cutoff, repository+SHA and event deduplication, fail-closed conflicts, explicit unknown states, pinned parents/baselines and non-integration classification.
- Unit coverage for the one-second integration boundary, duplicate and contradictory records, missing evidence/worker receipts, whitespace-candidate limits and unsupported commit/deployment fields.

### Fixed
- Reject provider events timestamped after `observed_at` as causally unobservable (`invalid`) instead of including them.
- Require the canonical `input_sha256` for a completed worker receipt under `--require-worker` (missing digest is `unknown`), while keeping standalone validation worker-optional.
- Treat incomplete provider coverage as `unknown` even when the event is after cutoff; only complete future integration events are `excluded-by-cutoff`.

### Scope
- Evidence interpretation only; relies on the existing contribution-audit `collect.py` for local Git collection and never infers identity grading or deployment.
