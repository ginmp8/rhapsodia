# Changelog

## [0.21.0] - Draft

- Added UI Authoring 0.2.0 (#83) as the single frontend UI authoring entry: direct single-axis mode plus composed multi-axis orchestration over `ui-surface-design` 0.1.0, `ui-interaction-accessibility` 0.1.0, and existing `perceptual-validation`; shared `dynamic-workflow-plan/v1` and `orchestration-evidence/v1` contracts/helper/tests/evals, single-writer safety, honest blocked/partial semantics, independent frozen-diff review routed to Code Review, and concept-only UI source provenance with HOLD list and incomplete-census caveat. The catalog grows to 96 skills; structural tests make no live host, browser, or independent-review execution claim.
- Added Video Transcript 1.1.0 (#82) tiered acquisition: validated exact-original-language offline cache with bounded provenance validation (native/ASR kinds require matching language and importedAt), strict original-language caption API plus yt-dlp 2026.12.12 compatibility-target subtitle-only stage, context/reason-phrase terminal restriction classification including region unavailability, redirecting, `RequestBlocked`/`IpBlocked` and trailing status-punctuation tightening, explicitly authorized audio-only plus optional hard-bounded subprocess local faster-whisper ASR (scratch result-file protocol decoupling valid transcripts from the 256 KiB tool stdout bound) with optional ffprobe audio-only verification, and manual browser-panel fallback last with original language code, typed outcomes and provenance. No protected music acquisition or paid/member/DRM content circumvention is allowed. Existing commands and archive compatibility are preserved; `docs/VERSIONING.md` records 1.1.0. The [candidate notes](docs/releases/0.21.0.md) cover catalog changes and outstanding qualification work.

## [0.20.2] - Unreleased

- Released issue #78's Codex native skill metadata projection. Native no-model controls reported 92 canonical skills, 18 interfaces and 68 policy warnings, then 92 projected skills, 86 interfaces and zero warnings. All 68 changed files were metadata-only; canonical skill files and the existing Deep Research projection remain unchanged. See the [release notes](docs/releases/0.20.2.md).

## [0.20.1]

- Added a stable publisher for version increases on main (#69). It checks both validation runs, compares the packaged ZIP with a local rebuild and binds publication to the original commit and draft ID. See the [release notes](docs/releases/0.20.1.md).

## [0.20.0]

- Runtime Harness 1.3.2 rejects redirected runtime roots and checks each workspace path component before automatic skill discovery (#76).
- Git history scans accept a revision or range and reserve `--all` for all history (#74).
- Bug Security Hunter packaging uses its bundled validator in isolated Python before creating outputs (#75).
- Local Graph Engine 3.3.0 adds unresolved Python attribute call sites (#66) and streams canonical logical hashing for the same snapshot digest (#67). Storage and schema versions stay unchanged.
- CI checks strict YAML frontmatter (#72). Quoting one description preserves its meaning and skill version. The pinned parser is test-only.
- Updated package and marketplace projections. See [candidate notes](docs/releases/0.20.0.md) for the graph size tradeoff and validation limits.

## [0.19.1] - 2026-12-31

### Changed
- The `secure-code-review` working-tree secret scanner includes Blood source and package candidates, reports explicitly selected unsupported files, and fails closed on unsupported or special-file inputs with bounded traversal.
- Added focused regression coverage for Blood detections and unsupported/special-file handling.
- Prepared package metadata and generated host manifests for 0.19.1. No new capabilities, skills, or dependencies were added; no claim is made that issue #63 is fixed.

### Scope
- Candidate source preparation only. No Git tag or release publication was created.

## [0.19.0] - 2026-12-30

### Added
- Contribution Audit v0.1.0: a first-party portable skill for commit, day and period contribution audits, with deterministic Git collection, traceable integration and evidence-based classification.
- Optional GitHub and Azure deployment lineage, GitHub Actions and pipeline evidence, and multilingual reports with English defaults.
- Two standalone contribution specialists, `contribution-audit-integration` and `contribution-audit-delivery`, assess historical integration and build or deployment evidence at a cutoff.
- Two standalone review specialists, `code-standards-review` and `pr-spec-delta-review`, assess repository rules and original requirements respectively. Both retain the Code Review workflow’s MIT notice alongside Apache-2.0.
- A read-only observer summarizes supplied Codex or Copilot JSONL traces as `native-execution-observation/v1`. Its synthetic tests exercise parsing without claiming live execution.
- Application Security Audit v0.1.0 and eight focused web application security specialists. Nine fixed scenarios preserve the existing `secure-code-review` secrets authority; broad review requires distinct bounded worker sessions, a pinned source identity, host-trace evidence and independent `bug-security-hunter` cross-domain review.
- Skill Orchestration Design v0.1.0 guides cohesion, package topology, authoring ownership, compatibility, and direct versus composed acceptance using existing Creator Juiced, Booster, and workflow evidence contracts.
- Added adaptive-workflow-orchestration v0.1.0 as a first-tracked package version and the neutral `orchestration-evidence/v1` sidecar; existing dynamic plan and handoff schemas remain unchanged.

### Changed
- Code Review v0.2.0 requires distinct observed contexts and receipts for combined coverage. Call either specialist directly for single-axis work. See the [migration notes](skills/code-review/CHANGELOG.md).
- The 0.19.0 catalog contains 92 skills and eight native profiles. All 15 skills added since 0.18.1 start at 0.1.0.

### Scope
- Source preparation only; no release tag, publication or host installation.

## [0.18.1] - 2026-12-26

### Added
- Byte-pinned native Codex metadata projection for the Deep Research Suite, with six offline projector tests in the Linux release workflow.

### Changed
- Prepared package metadata and generated host manifests for 0.18.1 while retaining the 77-skill, eight-agent inventory and independent semantic versions.

### Scope
- Source preparation only; this change creates no tag or published release.

## [0.18.0] - 2026-11-14

### Added
- Deterministic PR Audit v0.2.0, a first-party Agent Skill with SHA-pinned GitHub issue/PR capture, explicit criterion checks, immutable evidence, byte-identical report replay, and candidate comparison.
- Standard-library Python CLI under `skills/deterministic-pr-audit/scripts/` plus the repository-level `scripts/deterministic_pr_audit.py` entrypoint.
- Twenty-three offline regression tests for snapshot integrity, scoped requirement scoring, source SHA pinning, verification receipts, repeatability, and comparison guards.
- Cross-host icon and optional ChatGPT/Codex metadata for the new skill.

### Changed
- Distribution from 76 to 77 Skills and package metadata from 0.17.0 to 0.18.0; retained eight agents and independent existing semantic contract versions.
- License registry and standalone packaging inventory synchronized with the added first-party skill.

### Fixed
- Deterministic PR Audit no longer reports 0% implementation when no checks were executed; adds a preflight evidence gate and separates parent REQs from acceptance criteria.
- Branch Reconciliation v0.1.1 accepts ordinary CRLF resolution files during deterministic whitespace checks on Windows while retaining rejection of genuine trailing whitespace.
- Deterministic PR Audit mocks the GitHub CLI subprocess boundary during offline capture tests, preserving pagination checks without platform-specific shell parsing or access to the runner's real `gh`.
- Reverse Engineering v0.3.1 fixes restricted-environment Windows subprocess startup and accommodates bounded Java compiler cold-start latency; CI reports reverse-engineering regression failures in a dedicated step instead of masking an earlier nonzero exit.

### Limitations
- Repeatability applies only to frozen evidence and approved assertions; arbitrary requirements are not automatically understood or proven. Live GitHub capture and full-repository CI were not exercised by the standalone offline test suite.

## [0.17.0] - 2026-11-08

### Added
- Seven independently versioned Matt Pocock-derived Agent Skills: Grilling, explicit Grill Me alias, Grill with Docs, Domain Modeling, Wayfinder, Retro, and two-axis Code Review.
- Domain glossary/ADR reference formats, decision map contract, code smell reference, activation examples, package source identities and MIT license preservation.
- An interview/decision workflow user guide and deterministic distribution and portability tests for the new packages.
- Seven independently designed SVG icons, OpenAI skill UI metadata, and portable fallback behavior for hosts without skill-to-skill dispatch.

### Changed
- Corrected first-party ownership of Premortem Analysis: moved its unchanged ginmp8 MIT license out of third-party notices and added explicit `Copyright (c) 2026 ginmp8` attribution to the root Apache-2.0 LICENSE, with source manifests and standalone-export references updated.
- Consolidated the seven Matt Pocock notices and **all 22 remaining legal notice files** across the 76-skill catalog into a central, exact-byte license registry; retained source attribution, Archify runtime notice embedding, and license-complete standalone exports.
- Replaced repeated boilerplate in seven `SOURCE.md` files with compact immutable source references, and advanced the seven skill package versions to 0.1.2.
- Distribution inventory from 69 to 76 Skills, retaining eight native agent profiles and all existing semantic contract identities.
- Marketplace/plugin release metadata, documentation, portable CI checks and source-release evidence updated for 0.17.0.
- All seven candidate skill packages advanced from 0.1.0 to 0.1.1 to track the portability/UI metadata repair and regression tests.
- Audit Spec Implementation's existing optional Code Review dependency becomes satisfied by a bundled RhapsodIA specialist.

### Compatibility and source
- Grilling owns interview questions; Grill Me is only a command alias, while Grill with Docs composes Grilling and Domain Modeling.
- Nomia/Mago/Magia retain governance, technical planning and implementation ownership. No unauthorized issue writes, CI runs, releases or auto-promoted policy changes.
- Derived material is attributed to Matt Pocock's MIT-licensed mattpocock/skills via ginmp8/mattpocock-skills at commit `4ae2317ddb22b046e26455e4f9c9b3aaaf62212d`.

## [0.16.0] - 2026-11-08

### Added
- Spec-to-Implementation Audit coordinator v0.3.0 with frozen normative-source and candidate identities, five-stage dispatch, requirement-to-proof traceability and scoped verdicts.
- Five v0.2.0 local audit adapters for source criteria, code reachability, causal counterpaths, falsifiable verification oracles and original/candidate regression parity.
- Standard-library routing and report/stage-receipt validators, original activation fixtures and regression tests, and package identity notes for each new Skill.
- Branch Reconciliation v0.1.0: generic Git three-way tree synchronization, source/destination change preservation, reviewed conflict resolutions, single-parent commits, compare-and-swap local ref updates and real-Git regression tests.

### Changed
- Distribution count from 62 to 69 Skills, retaining eight agent profiles and independently versioned internal semantic contracts.
- Marketplace/plugin manifests, release documentation, source inventory, package-version checks and cross-platform CI for 0.16.0.

### Compatibility
- Existing RhapsodIA specialists are composed rather than duplicated. `sdd-reviewer` and `code-review` are optional external skills; local adapters remain usable without them.
- Audit workflows remain read-only by default and make no claims of unexecuted tests, independent delegation or full compliance without grounded evidence.
- Branch Reconciliation plans without reference mutation and requires explicit authorization before local apply; it never fetches or pushes remotely and cannot claim semantic parity solely from tree preservation.


## [0.15.0] - 2026-11-07

### Added
- Archify v3.2.0: upstream-derived diagram runtime with 10 native types, Explainer, deterministic CLI delivery, complete renderer/schema payload, license and source provenance.
- Archify Review v0.1.0: evidence-based Value/Cost/Impact evaluation with current-branch handling and contribution readiness policy.
- Archify Tuning v0.1.0: bounded, traceable visual-quality experiments; repository-only experiment scripts remain optional, not bundled.
- Versioned provenance, attribution and static integration regression checks for all three new packages.

### Changed
- Distribution and host marketplace metadata, release CI, source manifest and docs for 0.15.0, increasing the Skill inventory from 59 to 62 with eight agents unchanged.
- Cross-platform static validation and Linux Node.js CLI smoke checks for Archify, without claiming browser or host-activation parity.

### Compatibility and licensing
- Existing Skill packages, agent profiles and internal contracts are unchanged. New Archify packages preserve upstream Apache, historical MIT and pertinent third-party attributions. Commercial use of embedded marks remains subject to their own rights.


## [0.14.1] - 2026-10-26

### Fixed
- Shortened overlong discovery descriptions for ChatGPT compatibility without changing Skill responsibilities.
- Corrected the existing 1024-character validator allowances in Skill Booster and Skill Creator Juiced to a hard maximum of 500 Unicode characters.

### Added
- Catalog-wide frontmatter description validation and regression tests, enforced by release CI and the portable-host matrix.

### Changed
- Release metadata, README and distribution documentation for 0.14.1; maintained the 59-Skill and eight-agent inventory.


All notable changes to the RhapsodIA distribution are documented here. Individual Skills follow their own version histories and are not automatically bumped with the distribution.

## [0.14.0] - 2026-10-25

### Added
- Software Improvement Loop v0.1.0, packaged under `skills/software-improvement-loop/`, with four bounded improvement modes, frozen evaluation, isolation, regression gates, and limited iterations.
- A standard-library-only metrics comparator, unit tests, activation fixtures, and report templates.
- Pull-request-triggered full release checks and Skill tests in the Linux, Windows, and macOS portability matrix.

### Changed
- Advanced marketplace, host manifests, agent manifest, release workflows, version assertions, README, and source inventory to distribution version 0.14.0.
- Added Skill archive inventory checks while retaining independent Skill versions, internal semantic contracts, and eight native agent profiles.

### Validation
- Full release and cross-platform CI must pass before acceptance. Structural checks do not establish native-host activation or real software performance gains.

## [0.13.0] - 2026-10-20

- Added portable capability-discovery v0.1.0 and standalone installer support; retained the previous 57 Skills and eight agent profiles. See [release notes](docs/releases/0.13.0.md).

## [0.12.0]

- Added causal-flow-comprehension and selective-decision, research, and evidence-workflow improvements. See [release notes](docs/releases/0.12.0.md).

Historical releases remain in [docs/releases/](docs/releases/).
