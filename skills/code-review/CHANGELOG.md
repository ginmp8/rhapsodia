# Changelog

## [0.2.0] - 2026-12-30

### Changed
- Redesigned the combined review as a thin, host-neutral orchestrator for the
  predeclared Standards (`code-standards-review`) and Spec (`pr-spec-delta-review`)
  axes. Separate observed host-native contexts are required for combined coverage;
  missing capability or receipts returns `blocked`/`partial`, and direct fallback
  is explicitly non-independent.
- Added `code-review-orchestration/v1` with deterministic plan/digest helpers,
  distinct receipt validation, legacy non-independent input compatibility, and
  references to existing deterministic history/dedup ownership.
- Moved canonical smell baseline ownership to `code-standards-review` while keeping
  the old path as a compatibility pointer.

### Migration from 0.1.2
- Call `code-standards-review` or `pr-spec-delta-review` directly for one axis.
  For combined review, provide both specialists, the original spec and a host
  that can supply distinct contexts and receipts for the same frozen diff.
  Sequential passes and legacy reports no longer satisfy combined coverage.
- The offline orchestration tests cover capability checks, receipt validation
  and retry handling. Live host execution requires separate evidence.

## [0.1.2] - 2026-11-08

### Changed
- Consolidated the repeated Matt Pocock MIT license text at the repository root while preserving the complete original copyright and permission notice.
- Kept pinned source provenance in a shorter `SOURCE.md`; standalone skill ZIPs still include the full notice through `scripts/package_attributed_skill.py`.
- No workflow, activation, ownership, tools or runtime behavior changed.

## [0.1.1] - 2026-11-08

### Fixed
- Added a portable self-contained SVG icon and complete ChatGPT/Codex discovery metadata (`icon_small`, `icon_large`, `brand_color` and a default prompt).
- Added host-independent structural compatibility gates and documented required capability fallbacks for the 0.17.0 distribution.

### Compatibility
- The OpenAI adapter is optional; canonical Agent Skills instructions remain usable by other compatible hosts.
- This patch does not transfer responsibility to or from Nomia, Mago, Magia or other established RhapsodIA capabilities.

## [0.1.0] - 2026-11-08

### Added
- Introduced the RhapsodIA-adapted Code Review capability, grounded in Matt Pocock's MIT-licensed workflow.
- Clarified the portable invocation and the RhapsodIA Nomia/Mago/Magia ownership boundaries.
- Added immutable upstream provenance, MIT license notice and discoverable host metadata.

### Compatibility
- Initial independently versioned RhapsodIA package. Does not change existing skill or internal-contract versions.
- Execution, subagent delegation and persistent writes depend on host capabilities and authorization; no unperformed validation is claimed.
