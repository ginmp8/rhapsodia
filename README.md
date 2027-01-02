# RhapsodIA

## 0.21.0 — local draft

[Candidate scope and outstanding checks](docs/releases/0.21.0.md) cover dependency review, native skill distribution, frontend UI orchestration (UI Authoring 0.2.0 plus standalone `ui-surface-design` and `ui-interaction-accessibility` 0.1.0), local transcript import and search, causal oracle checks and Python call resolution. The catalog carries 96 skills; composed UI evidence is structural-only with no live host or independent-review execution claim. Host qualification remains pending.

## 0.20.2 — Codex native skill metadata

This patch releases the issue #78 Codex metadata projection. Native no-model controls reported 92 canonical skills, 18 native interfaces and 68 policy warnings; the projected catalog retained 92 skills with 86 interfaces and zero policy warnings. All 68 changed files are metadata-only, the synthetic CHATGPT-only policy was absent, explicit `false` did not enter the rendered prompt, and invalid API fallback was observed. All 2,844 canonical skill files remain byte-identical to the pinned 0.20.1 catalog. See the [release notes](docs/releases/0.20.2.md).

## 0.20.1 — Stable release automation

The [publisher for #69](docs/releases/0.20.1.md) checks both main-branch workflows and rebuilds the release ZIP before publication. Pull requests run read-only validation. All 92 skill packages are unchanged.

## 0.20.0 — Python call evidence and snapshot hashing

[Local Graph Engine 3.3.0](skills/local-graph-engine/README.md) records Python attribute calls without resolving receivers and streams canonical snapshot hashing. CI also checks strict YAML frontmatter with a pinned test-only parser. The candidate retains 92 skills and eight native profiles. See the [measurements and limits](docs/releases/0.20.0.md).

## 0.19.1 — Blood scanner coverage and fail-closed input handling

RhapsodIA **0.19.1** prepares **92 independently versioned Agent Skills** and retains eight native agent profiles. This candidate narrows secret scanner coverage for Blood sources and reports unsupported or special-file inputs through bounded fail-closed handling. See the [release notes](docs/releases/0.19.1.md). No new capabilities, skills, or dependencies are added.

- [Contribution Audit](skills/contribution-audit/SKILL.md) reconstructs Git timelines for a commit, day or period. Use [Integration](skills/contribution-audit-integration/SKILL.md) to check when a change reached a branch and [Delivery](skills/contribution-audit-delivery/SKILL.md) to check a build attempt, deployment or rollback at a cutoff.
- [Code Review](skills/code-review/SKILL.md) v0.2.0 requires separate observed host contexts for combined review. Call [Code Standards Review](skills/code-standards-review/SKILL.md) or [PR Spec Delta Review](skills/pr-spec-delta-review/SKILL.md) directly for one axis. Use [Deterministic PR Audit](skills/deterministic-pr-audit/SKILL.md) for specification grading.
- The [web application security suite](skills/application-security-audit/SKILL.md) v0.1.0 routes [nine scenarios](skills/application-security-audit/references/scenario-ownership.md) across eight new specialists and the existing secret-review owner. Broad audits require bounded worker sessions and independent cross-domain review.

- [Skill Orchestration Design](skills/skill-orchestration-design/SKILL.md) v0.1.0 guides new and existing skill packages toward cohesive standalone specialists and a composed orchestrator when justified. It hands creation and topology redesign to Creator Juiced, and architecture-preserving optimization to Booster.

## 0.18.1 — Native Deep Research metadata projection

RhapsodIA **0.18.1** retains 77 independently versioned Agent Skills and eight native agent profiles. This preparation adds a byte-pinned metadata projector for the documented native Codex CLI host and six offline projector tests in Linux release CI; the canonical skill manifest remains unchanged. The projector fails closed when the platform lacks `O_NOFOLLOW`. See [0.18.1 release notes](docs/releases/0.18.1.md) and [changelog](CHANGELOG.md).

## 0.18.0 — Deterministic PR audits and reproducible scoring

RhapsodIA **0.18.0** prepares **77 independently versioned Agent Skills** and retains eight native agent profiles. The new [Deterministic PR Audit](skills/deterministic-pr-audit/SKILL.md) v0.2.0 adds a Python standard-library CLI to capture GitHub PR/issue snapshots, map acceptance criteria to explicit checks, validate pinned Git objects and test receipts, and produce repeatable evidence-backed completion scores. A repository-level entrypoint is available at `python scripts/deterministic_pr_audit.py --help`.

**Reproducibility boundary:** identical frozen source, requirements, check plan, evidence and algorithm yield byte-identical JSON/Markdown reports. The initial mapping of natural-language requirements and the adequacy of test assertions require independent review; the tool does not infer semantic correctness or award completion for unchecked work. Audits without executed evidence report NOT ASSESSED / N/A, never 0% implemented. Live GitHub capture needs authenticated `gh`; focused test execution is explicit and isolated. See [0.18.0 release notes](docs/releases/0.18.0.md), [usage guide](skills/deterministic-pr-audit/README.md) and [changelog](CHANGELOG.md).

## 0.17.0 — Decision interviews, mapping and evidence-based review

RhapsodIA **0.17.0** prepares **76 independently versioned Agent Skills** and retains eight native agent profiles. Seven [MIT-attributed adaptations](docs/releases/0.17.0.md) based on Matt Pocock's skills introduce [Grilling](skills/grilling/SKILL.md), [Grill Me](skills/grill-me/SKILL.md), [Grill with Docs](skills/grill-with-docs/SKILL.md), [Domain Modeling](skills/domain-modeling/SKILL.md), [Wayfinder](skills/wayfinder/SKILL.md), [Retro](skills/retro/SKILL.md), and [Code Review](skills/code-review/SKILL.md).

**Grill Me is an explicit alias of Grilling**, not a second interview engine. Grill with Docs composes Grilling and Domain Modeling for approved decision documentation; Wayfinder carries unresolved decisions across sessions. Code Review adds separate coding-standards and spec-conformance axes, complementary to the existing [Audit Spec Implementation](skills/audit-spec-implementation/SKILL.md) coordinator. Retro proposes evidence-backed improvements without silently changing tests or policy.

The new Skills preserve RhapsodIA's existing [Nomia](skills/nomia/SKILL.md) (governance), [Mago](skills/mago/SKILL.md) (technical planning), and [Magia](skills/magia/SKILL.md) (implementation) authority boundaries. Original author, pinned fork revision and MIT license accompany each package; this is an independently maintained adaptation, not an upstream endorsement. Existing agent profiles, package-independent semantic contracts and previous release history remain unchanged. See [0.17.0 release notes](docs/releases/0.17.0.md), the [interview guide](docs/interview-and-decision-workflows.md), [source attribution](docs/public-source-attribution-audit.md) and [changelog](CHANGELOG.md).

## 0.16.0 — Spec conformance and Git branch reconciliation

RhapsodIA **0.16.0** distributes **69 independently versioned Agent Skills** and retains eight native agent profiles. The six new [spec-conformance skills](skills/audit-spec-implementation/SKILL.md) add a frozen-requirements audit coordinator and dedicated adapters for criteria extraction, implementation reachability, causal behavior, verification oracles, and regression/parity checks.

The coordinator preserves requirement IDs, original source revisions, exact base/head commit identities and separate proof classifications. It prefers existing RhapsodIA specialists ([Reverse Engineering](skills/reverse-engineering/SKILL.md), [Causal Flow Comprehension](skills/causal-flow-comprehension/SKILL.md), and [Test Oracle Engineering](skills/test-oracle-engineering/SKILL.md)) when available and eligible, with documented local fallback adapters. External `sdd-reviewer` and `code-review` remain optional; this release does not bundle them.

The [Branch Reconciliation v0.1.0](skills/branch-reconciliation/SKILL.md) Skill adds source-to-destination Git tree integration with frozen SHAs, complete tracked-path checks, explicit conflict resolutions, and single-parent commits. The helper never fetches, force-pushes, publishes, or executes project tests implicitly. Source-only changes and destination-only customizations are preserved, while concurrently edited paths require semantic review and separate regression evidence.

**Release scope:** additive read-only audits and a separately authorized local Git reconciliation workflow, with Python standard-library validation utilities. The existing eight agents, governance boundaries, semantic contract identities and previous Skill behavior are unchanged. Routing plans do not execute tests or imply independent review. See [0.16.0 release notes](docs/releases/0.16.0.md) and [changelog](CHANGELOG.md).

## 0.15.0 — Archify visualization and review suite

RhapsodIA **0.15.0** distributes **62 independently versioned Agent Skills** and retains eight native agent profiles. It adds three source-attributed Archify packages: [Archify v3.2.0](skills/archify/SKILL.md) for ten types of interactive diagrams and one-page Explainers; [Archify Review v0.1.0](skills/archify-review/SKILL.md) for evidence-backed issue and PR decisions; and [Archify Tuning v0.1.0](skills/archify-tuning/SKILL.md) for controlled diagram-quality experiments.

Archify is an independent adaptation of [tt-a1i/archify](https://github.com/tt-a1i/archify), based on `ginmp8/archify` commit `a4065941f12be7967436261d9934784e381d423c`. The renderer/runtime remains upstream-derived; packaging and authoring guidance are adapted for Agent Skills distribution. Original Apache-2.0, historical MIT, and relevant third-party notices are preserved in each package. The optional Tuning experiment scripts require a separate compatible Archify checkout and are not bundled.

**Release scope:** additive Skill discovery and packaging. Existing 59 Skills, eight agents, Nomia/Mago/Magia boundaries, runtime session behavior and semantic contract identities remain unchanged. Validation distinguishes static/CLI checks from real browser and host-native behavior. See [0.15.0 release notes](docs/releases/0.15.0.md), [changelog](CHANGELOG.md), and [source attribution](docs/public-source-attribution-audit.md).


## 0.14.1 — ChatGPT discovery metadata compatibility

RhapsodIA **0.14.1** maintains 59 Skills and eight agent profiles. Every canonical `SKILL.md` description is now limited to 500 Unicode characters, preserving activation and exclusion boundaries. **Skill Booster** and **Skill Creator Juiced** enforce this limit when optimizing or creating Skills, and their frontmatter validators reject longer descriptions. A standard-library catalog validator and regression tests run in both release CI and the cross-platform matrix.

The distribution remains otherwise compatible with 0.14.0; internal semantic contract versions are unchanged. See the [0.14.1 release notes](docs/releases/0.14.1.md) and [changelog](CHANGELOG.md).


## 0.14.0 — bounded, evidence-driven software improvement

RhapsodIA **0.14.0** includes **59 portable Agent Skills and eight native agent profiles**. It adds the independently versioned [Software Improvement Loop v0.1.0](skills/software-improvement-loop/SKILL.md), distributed from the canonical `skills/` directory and available to host-native Skill discovery.

Software Improvement Loop supports four bounded modes: performance, feature improvement, test hardening, and behavior-preserving simplification. It freezes acceptance evidence before making changes, isolates candidate work, limits iteration, executes regression gates, and reports a defensible keep/revert/inconclusive/blocked outcome. Its standard-library-only metric comparator supports numeric analysis, but does not execute benchmarks or certify performance gains. A coding agent remains responsible for authorized execution; PandaCode integration is optional and is not a prerequisite.

The release preserves previous agents, required Runtime Harness and Local Graph sessions, all existing Skill version identities, and internal semantic contract versions. Generated plugin manifests, archive paths, source provenance, version assertions, and release CI are synchronized to `0.14.0`. Pull requests now run the full release validation workflow in addition to the platform portability matrix.

See the [0.14.0 release notes](docs/releases/0.14.0.md), [distribution changelog](CHANGELOG.md), and [Skill changelog](skills/software-improvement-loop/CHANGELOG.md). Structural and CI checks cannot establish native-host activation, real-world improvement, or cross-host model behavior.

## 0.13.0 — deployable capability discovery and preserved 0.12.0 improvements

RhapsodIA **0.13.0** includes **58 Agent Skills and eight native agent profiles**. It is rebased on the updated user-supplied 0.12.0 source, preserving the improved metamorphic-test work in Skill Benchmark, Reproducibility Engineer and Skill Prompt/Activation Review, plus previously corrected script/test behavior. The earlier 0.12.1 candidate is not the source baseline.

When a task requires a specialist and the match is unclear, agents may load the installed optional **`capability-discovery`** Skill through host-native discovery after mandatory Runtime Harness/Local Graph bootstrap. The Skill owns its complete `SKILL.md`, read-only `scripts/capability_directory.py`, references, evals and tests; it does **not** rely on `docs/agents/` paths installed alongside agents. Matches are evidence-bounded candidates, never a list of all host-installed Skills, permission grants, or agent invocations. Existing Nomia/Mago/Magia ownership, Supervisor delegation allowlist and Adhoc inline execution are unchanged.

The standalone `scripts/install_agents.py` now copies the eight agent profiles **and** the full optional discovery Skill into `.github/skills/capability-discovery/` by default (or recognizes an already installed compatible root); `--agents-only` explicitly skips the new copy and relies on host-native selection. Required domain and session Skills remain separately preinstalled prerequisites. Plugin installs expose the Skill via their native `skills/` component. Actual Cursor, Claude, Copilot and Codex invocation behavior requires separate host tests.

[0.13.0 release notes](docs/releases/0.13.0.md).

## 0.12.0 — causal flow, selective decisions and evidence coverage

### Current distribution

RhapsodIA **0.12.0** contains **57 Agent Skills and eight native agent profiles**.
It preserves the complete preceding `main` source baseline and adds the independently
versioned [Causal Flow Comprehension](skills/causal-flow-comprehension/SKILL.md) skill.
Existing skill packages remain independently versioned; internal JSON schemas and
agent-system contract versions are not automatically advanced with the distribution.

The 0.12.0 changes emphasize falsifiable causal-flow reconstruction, bounded
selective decisions with uncertainty and escalation, coverage of dispersed or
middle-position evidence, safer alternate-path analysis, and explicit validation
limits. Relevant updated skills include Decision Engine 2.2.0, Deep Research Suite
0.3.0, Reverse Engineering 0.3.0, Skill Booster 0.3.0, Skill Benchmark 0.3.0,
Operational Context 1.1.0, Skill Token Efficient 0.2.0, Reproducibility Engineer
0.1.0, and Skill Prompt and Activation Review 0.1.0.

The latter updates add bounded metamorphic-evidence guidance for reproducibility,
benchmark consistency, and activation review. They preserve ownership boundaries
and do not claim measured model behavior.

**Required session controls are unchanged:** all eight native agents must use
Runtime Harness and Local Graph Engine before task work unless the user explicitly
disables either one independently for that request. Graph data never replaces
source authority; domain ownership, frozen evaluators, safety/authorization gates,
and independent evidence remain mandatory. Adhoc executes authorized direct work
without bypassing governed orchestration or verification.

Start with [required sessions](docs/runtime/REQUIRED-SESSION.md),
[agent architecture](docs/agents/ARCHITECTURE.md) and
[0.12.0 release notes](docs/releases/0.12.0.md).
Structural and deterministic checks do not establish native-host/model behavior,
measured reliability improvements or cross-platform runtime equivalence.
Do not commit private runtime state or secrets.

## 0.11.0 (historical) - Required sessions, persistent workspace knowledge and direct Adhoc

## Reading guide

**Purpose:** Explain the 0.11.0 release and its required-session design history, preserving the original scope and evidence.
**Load when:** Checking 0.11.0 behavior or tracing the introduction of mandatory sessions and the Adhoc profile.
**Decision impact:** These safeguards remain required in 0.12.0; earlier release validation applies to its named version, not to the current distribution.

RhapsodIA **0.11.0** includes **56 Agent Skills and eight native agent profiles**.
All profiles require Runtime Harness and Local Graph Engine before task work; only explicit
user instructions can independently disable either component for that request. Missing state
is initialized, valid state reused, and missing permission/capability or corruption blocks.

A further **same-distribution-version working update** adds source-pinned execution
lessons (`workspace-knowledge-v2`) and read-only `review-lessons` to the existing
Graph memory. MAGIA verifies material consumer/public-path integration before treating
isolated green tests as feature completion. Independent review and frozen evaluators
remain required before any learned guidance changes an agent or skill. The distribution
stays **0.11.0**; the changed Skill packages retain independent SemVer identities.
These are candidate working bytes, not the original immutable 0.11.0 release identity.
See [execution learning](skills/local-graph-engine/references/execution-lessons.md) and
[traceability](docs/research/learning-loop-0.11.0.md).

The new **Rhapsodia Adhoc** performs direct authorized work with relevant skills inline,
without Supervisor or subagent orchestration. Supervisor retains governed delivery. Every
profile has a private-memory maintenance exception; domain ownership and proof gates remain.
Graph-first lookup, source-pinned learning, sanitized environment recipes and conservative
reconciliation replace repeated blind discovery without treating graph data as source truth.

Harness prevents repeated environment discovery; Graph preserves structural and operational
learning across agents and sessions in the approved workspace. Reuse current relevant knowledge,
read the necessary source, investigate unresolved scope and retain only meaningful new findings.
No new reusable knowledge is a valid reported outcome, not a reason to create filler records.
Measure useful verified reuse rather than graph size or invocation counts; source authority,
permissions and fresh proof remain unchanged. The [learning guide](skills/local-graph-engine/references/workspace-learning.md)
contains practical record-selection and troubleshooting examples.

Start with [required sessions](docs/runtime/REQUIRED-SESSION.md), [agent architecture](docs/agents/ARCHITECTURE.md)
and [0.11.0 release notes](docs/releases/0.11.0.md). CLI/structural checks do not prove native
host/model adherence or actual token savings. No runtime state belongs in version control.

### Reverse Engineering — Dynamic Investigation & Behavioral Auditing

**Skill version: 0.2.0**

The RhapsodIA **0.11.0** distribution includes an independently versioned update to
[Reverse Engineering + Behavioral Reconstruction](skills/reverse-engineering/README.md).
It expands static analysis and finite behavioral verification into a broader application
investigation toolkit while preserving the skill's existing contracts and trust boundaries.

#### Highlights

- **Dynamic web investigation:** `web_investigator.py` is the sole supported Playwright
  entrypoint, with bounded navigation and interactions, DOM/network/console observations,
  element-text hashes, optional screenshots, viewport measurements and same-origin exploration.
- **Functional and performance auditing:** `web_audit.py` evaluates recorded UI and HTTP
  evidence against explicit policies, including timing, layout and response security-header
  checks. Results are explicitly `pass`, `fail` or `incomplete`; missing evidence is not success.
- **Passive security analysis:** `source_marker_scan.py` reports redacted credential-marker
  matches without validating or attempting to use discovered values.
- **Evidence correlation:** browser requests are associated with candidate API routes and
  persisted in the SQLite evidence graph; inferred relationships remain labeled as inferred.
- **Restricted-environment support:** approved offline HTML fixtures allow browser interaction
  tests when HTTP navigation is unavailable, without presenting fixture results as HTTP evidence.
- The six existing modes, 13 MCP tools, static analyzers, behavioral V1/V2 contracts and
  differential verification remain available. Playwright, Chromium and external analyzers
  remain optional; the package does not install or download them automatically.

#### Breaking change and migration

The standalone `scripts/browser_capture.py` CLI and Python import surface were removed.
Migrate browser captures to the supported entrypoint:

```sh
python3 scripts/web_investigator.py capture \
  --origin http://127.0.0.1:8080 \
  --actions approved-actions.json \
  --execute-authorized \
  --mutations-approved \
  -o trace.json
```

Interactive actions require explicit mutation approval in addition to authorization for
the trusted target. Trace consumers must migrate from `observations` to `steps` and `events`;
the output mode is now `web-investigation`, with no legacy alias. Python consumers should
import `checked_actions` and `inspect_browser` from `web_investigator` instead of
`browser_capture`. Existing behavioral V1/V2 records, MCP tool contracts and static-analysis
CLI commands are unchanged.

#### Portability and validation

The portable core remains Python 3.10+ and standard-library-only. Runtime capability detection,
explicit loading guidance, source traceability and the existing execution-authorization,
trust and evidence-integrity boundaries are retained. The package's recorded validation covers
its migration guards, trusted offline Playwright fixtures, functional-audit and evidence-graph
examples, and portable package structure. See the [skill changelog](skills/reverse-engineering/CHANGELOG.md)
for the change history and test details.

Browser HTTP navigation was not validated in the restricted ChatGPT sandbox; fixture execution
does not establish remote or backend behavior. Browser request interception is not OS-level
network isolation. Performance observations do not replace Core Web Vitals or Lighthouse, and
the bounded security checks do not replace full SAST, DAST, penetration testing or authorization
audits. Structural host compatibility does not establish runtime equivalence across platforms.


## Contents

- 0.14.0 - Bounded, evidence-driven software improvement
- 0.13.0 - Portable expertise discovery
- 0.12.0 - Causal flow, selective decisions and evidence coverage
- 0.11.0 (historical) - Required sessions, persistent workspace knowledge and direct Adhoc
- 0.10.0 (historical) - Selective agent activation, bounded decisions and prospective risk review
- 0.9.0 - Reverse engineering, deep research, premortems and portable skill lifecycle contracts
- 0.8.0 - Bounded operational context and evidence reuse
- 0.7.0 (historical) - Lazy shared runtime knowledge and compact agent handoffs
- 0.6.0 (historical) — Local graph workbench, interactive exploration, and PDF workbench
- 0.5.0 (historical) — Top-100 control surfaces and progressive loading
- Artifact-native workspace (Mags 2.0.0)
- Purpose
- Distribution scope
- Marketplace distribution
- Full repository model
- RhapsodIA usage model
- RhapsodIA Agents
- Validation in the full RhapsodIA repository
- Third-party and adapted content
- Design inspirations for this update
- License
- 0.3.0 (historical) — dual workflow architecture


## 0.10.0 (historical) - Selective agent activation, bounded decisions and prospective risk review

RhapsodIA **0.10.0** retains 56 Agent Skills and seven native agent profiles, with no change to their canonical lifecycle ownership, native delegation permissions or skill-local versions.

- Agent descriptions better distinguish governance (Nomia), technical planning (Mago), execution (Magia), read-only analysis, independent proof, orchestration and derived presentation.
- Three optional semantic capabilities connect existing bundled skills without pinned runtime names: bounded choices (Decision Engine), prospective plan-failure hypotheses (Premortem Analysis), and a minimal post-answer uncertainty question (Discernment Nudge). Each has explicit non-activation cases, ownership limits and no automatic approval.
- Repeated runtime-context instructions are condensed while preserving permission, freshness, cache and handoff safeguards. Agent routing scenarios and static regression guards cover selection and exclusions.
- Marketplace and host manifests, both release workflows and the Agent manifest are aligned to 0.10.0. Individual skill package releases and contracts are unchanged.
- Source correction (same pre-publication 0.10.0 identity, distinct archive): all seven `.agent.md` control planes fit within 100 physical lines; critical routing, authority, stop, output and checkpoint rules are validated within the first 100 lines. Long agent reference docs now have decision-useful previews and synchronized heading maps. The standalone agent installer still requires no bundled `docs/agents/` files.

See [0.10.0 release notes](docs/releases/0.10.0.md) and [agent integration guidance](docs/agents/ARCHITECTURE.md). Token counts are estimates until comparable model/runtime measurements exist; scenario descriptions alone are not executed activation results.

## 0.9.0 - Reverse engineering, deep research, premortems and portable skill lifecycle contracts

RhapsodIA 0.9.0 contains **56 Agent Skills and seven native agent profiles**. It adds
[Reverse Engineering](skills/reverse-engineering/SKILL.md),
[Deep Research Suite](skills/deep-research-suite/SKILL.md), and
[Premortem Analysis](skills/premortem-analysis/SKILL.md), and updates the
Skill Token Efficient, Skill Booster, Skill Creator Juiced, and Skill Benchmark packages.

- Reverse Engineering provides offline multi-format inspection, traceable behavioral characterization and bounded, explicitly authorized runtime probes; external tools remain optional.
- Deep Research Suite validates source-linked results, enforces safer resume/freshness identity and distinguishes complete from partial reporting. Some legacy results require revalidation.
- Premortem Analysis 0.1.0 examines plausible future failure chains in proposed plans using evidence-aware quick, standard and governed modes; recommendations remain advisory and require owner approval.
- Token-efficiency knowledge has a single owner (`skill-opt.token-efficiency` v1); Booster and Creator are consumers, Benchmark is an independent validator, and all can operate without the optional provider.
- Skill packages being created or optimized now require an explicit root `VERSION` and matching `CHANGELOG.md`; this release includes those identities for newly added and modified packages without rewriting legacy untouched skills.
- Marketplace, agent manifests, release checks and both CI release workflows are aligned with 0.9.0.

Read [release notes](docs/releases/0.9.0.md), [upgrade guide](docs/runtime/MIGRATION-0.9.0.md)
and [validation evidence](docs/releases/validation-0.9.0.json).
No host/model performance, external toolchain success, remote deployment or published tag is claimed.

## 0.8.0 - Bounded operational context and evidence reuse

RhapsodIA 0.8.0 includes **53 Agent Skills and seven native agent profiles**. It adds
**Operational Context 1.0.0** and extends **Runtime Harness to 1.2.0**, without replacing
Nomia/Mago/Magia/Verifier ownership or requiring another orchestration runtime.

- Reference-first task packs, mandatory-context guards, stable-prefix composition and bounded log cards.
- Current artifact/evidence references; conservative hermetic action-result lookup without executing/restoring commands or skipping fresh proof.
- Reported usage normalization, strict paired comparisons, single/serial-first delegation and selective graph retrieval.
- Tool/proof-pinned capabilities, typed discovery failures, scoped strategy statistics and full/delta handoffs.
- Modern 2026-07-28 read-only stdio MCP discovery/catalog caching alongside preserved legacy clients.
- Explicit quarantined cross-workspace pointer exchange and cooperative work leases, never automatic trust or workflow transfer.

Read [release notes](docs/releases/0.8.0.md), [upgrade instructions](docs/runtime/MIGRATION-0.8.0.md),
[operational architecture](docs/runtime/OPERATIONAL-CONTEXT.md) and [validation evidence](docs/releases/validation-0.8.0.json).
The standalone [Operational Context skill](skills/operational-context/SKILL.md) provides
progressive command/schema discovery. Existing work remains valid with optional helpers absent.

These mechanisms are implemented and locally tested. Native IDE/model sessions and paid-token
or end-to-end agent-speed gains are not asserted; missing usage remains null and platform CI
must run before claiming its environments passed. No network service or hidden hook is started.

## 0.7.0 (historical) - Lazy shared runtime knowledge and compact agent handoffs

RhapsodIA 0.7.0 adds **Runtime Harness**, a portable Python-standard-library layer
that lets agents reuse environment knowledge instead of repeatedly searching for tools,
skills, scripts and local resources. The catalog contains **52 Agent Skills and seven
agent profiles**.

- Minimal bootstrap: running Python + bounded skill/agent catalogs only.
- Lazy `ensure tool://<id>` discovery for exactly the dependency an authorized agent needs.
- Cross-agent immutable snapshot sharing with atomic merge; agents never edit runtime state directly.
- Negative missing-tool cache bound to TTL and PATH/PATHEXT fingerprint.
- `observe-tool` and `observe-resource` for mechanically verifiable reusable locations.
- Exact `tool://`, `skill://`, `agent://`, `resource://`, `repo://` and workspace lookups.
- Compact content-pinned handoffs; resource changes invalidate old pins without forcing full rediscovery.
- Read-only `resolve/context` and MCP; publication never expands an agent's existing authority.
- No mandatory database, graph service, shell, cloud, model provider or third-party Python package.
- All seven agents know how to reuse, discover and share bounded runtime observations while preserving domain ownership.

Start with [Runtime Harness](skills/runtime-harness/README.md). Read the complete
[0.7.0 release notes](docs/releases/0.7.0.md) and [migration guide](docs/runtime/MIGRATION-0.7.0.md).
Host configuration remains opt-in; installing the ZIP alone does not start hooks/services.

## 0.6.0 (historical) — Local graph workbench, interactive exploration, and PDF workbench

RhapsodIA 0.6.0 expands the catalog with three portable skills: `local-graph-engine`, `local-graph-explorer`, and `pdf-workbench`. The catalog now contains **51 Agent Skills and seven agent profiles**.

- `local-graph-engine` models, ingests, queries, analyzes, and exports evidence-backed local graphs in SQLite, including bounded context extraction and portable `GraphView` output.
- `local-graph-explorer` consumes the shared `graph-view-v1` contract and provides an offline interactive viewer with graph/table/timeline/matrix/summary views, node dragging, and finite directed walkthroughs.
- `pdf-workbench` provides capability-routed PDF inspection, extraction, editing, forms, OCR, redaction, rendering, and conformance-oriented validation with explicit safeguards for signed, XFA, encrypted, tagged, damaged, and untrusted PDFs.

This release also refines `skill-booster`, `skill-creator-juiced`, and `reproducibility-engineer` around eval-first evidence, catalog coexistence, runtime trust/authority boundaries, and model-neutral reproducibility. Package release metadata is `0.6.0`; skill-local semantic or implementation versions remain independently versioned.

Release validation now covers the three added skills, verifies their packaging, keeps the shared graph-view contract byte-identical across producer and viewer, and retains the existing agent/marketplace/version gates.

## 0.5.0 (historical) — Top-100 control surfaces and progressive loading

RhapsodIA 0.5.0 makes skill selection and safe task startup more reliable under partial context. For every long `SKILL.md` touched by this release, the primary control surface is moved into the first 100 physical lines: purpose and boundaries, material modes, a usable workflow, critical invariants, stop/acceptance conditions, and direct pointers to branch-specific resources.

The release updates **39 existing skills** and adds **three new skills** — `discernment-nudge`, `systematic-debugging`, and `visual-code-intelligence` — bringing the catalog to **48 Agent Skills and seven agent profiles**. Long authored supporting Markdown now follows a semantic-preview-first pattern with decision-useful `Purpose`, `Load when`, and `Decision impact` signals plus synchronized navigation, while one-hop discovery keeps required guidance directly reachable from `SKILL.md`.

The control-plane policy is enforced by the skill creation, optimization, reproducibility, traceability, and change-gating surfaces instead of relying on prose convention alone. Internal semantic contract versions remain independently versioned; this package release does not globally rewrite workflow/schema identities merely to match `0.5.0`.

Packaging remains deterministic and release metadata is validated from the canonical marketplace version before archive creation.

## Artifact-native workspace (Mags 2.0.0)

Mago, Magia and Nomia now operate on independent producer-owned artifacts by default. The supervisor routes the owner; that owner's skill decides which documents are necessary and returns live-validated `artifact_actions`. No Board, Workspace installation, external orchestrator, database or network service is required for domain work.

| Component | Owns | Never owns |
|---|---|---|
| Nomia | Governance in `docs/product/<work_item_id>` | Technical planning or execution evidence |
| Mago | Planning in `docs/specs/<work_item_id>` | Runtime execution or product priority |
| Magia | Execution records in `docs/implementation/<work_item_id>` | Mago task definitions/checkboxes or governance closure |
| Rhapsodia Workspace | Rebuildable catalog and local HTML views | Canonical source content, source metadata, or domain decisions |

The optional `rhapsodia-workspace` skill and bounded Workspace agent support portfolio, metadata updates, relations and per-skill views. Unknown states and missing relationships remain explicit. A snapshot is not a live watcher and an updated-at timeline is not reconstructed process history.

```bash
python skills/rhapsodia-workspace/scripts/workspace.py index --repo-root /path/to/project
python skills/rhapsodia-workspace/scripts/workspace.py render --repo-root /path/to/project
```

Open the generated `.rhapsodia/views/index.html` locally. Search, filter, inspect source hashes/relations, switch view/theme, or import/export snapshots without remote dependencies. Source content never executes in the viewer. See [the complete native workflow](docs/agents/ARTIFACT-ORCHESTRATION.md), [Workspace commands](skills/rhapsodia-workspace/references/commands.md), and [migration/rollback](skills/mago/references/ecosystem-migration.md).

Existing Board tools remain an explicit `legacy-board` compatibility profile, not the storage model for new work. The implemented owner-side migration copies recognized artifacts, preserves originals and supports hash-approved recovery. The coordinated Mags release must be installed as one exact-version set. Historical evaluator bytes are retained with explicit SHA-256 pins.

Release packaging is data-only. Run `scripts/validate_and_attest.py --target skills/mago --output /outside/repo/mago-validation.json --trust-target-code`, then pass that evidence to `skills/mago/scripts/package_skill.py --target skills/mago --output /outside/repo/skill.zip --validation-evidence /outside/repo/mago-validation.json --validate`. Repeat per skill. A changed tree invalidates its receipt. Executing validators requires an explicitly trusted target; merely packaging never executes target scripts.


A curated collection of Agent Skills, evaluation harnesses, benchmarks, delivery workflows, and native-host agent profiles for agent-assisted software and product work.

## Purpose

RhapsodIA organizes reusable skills, prompts, validation utilities, benchmarks, governance workflows, planning workflows, execution workflows, and agent profiles so they can be reused, inspected, validated, and evolved independently.

The broader repository is intentionally split by responsibility:

- **Skills** own reusable capabilities and their semantic contracts.
- **Agents** operate those capabilities with an explicit mission, authority boundary, tools, state, routing, and termination behavior.
- **Validators/evals** provide structural or behavioral evidence without becoming the source of domain truth.
- **Delivery workflows** preserve ownership between governance, technical planning, and execution.

The design goal is not to create one universal agent. It is to preserve clear ownership and let the host compose the smallest set of capabilities required for the active task.

## Distribution scope

The repository contains the complete RhapsodIA distribution: the canonical Skill catalog, Agent layer, documentation, validators, tests, and marketplace manifests. Release archives are built from this source tree; raw run evidence stays outside the source; the 0.8.0 release includes a portable validation summary and research trace records.

The root `MANIFEST.json` remains the deterministic manifest for the **Agent-layer distribution surface** (README, agent profiles, agent docs, installer/validator, and agent tests). Individual Skills own their own package/integration validation contracts. A full-project ZIP is therefore broader than the root Agent manifest by design.

Previously integrated capabilities retained by this release include:

- `test-oracle-engineering`: executable falsifiable proof contracts and receipts;
- `perceptual-validation`: optional semantic visual comparison with explicit invalid-state handling;
- `Rhapsodia Verifier`: independent executable proof operator around `test-oracle-engineering`.

The retained baseline also evolves `adaptive-workflow-orchestration` with backward-compatible `workflow-plan/v2` gated convergence while preserving `workflow-plan/v1`, and adds checkpoint-candidate semantics to the Magia execution surface.

See the [Rhapsodia Workspace documentation](docs/workspace/README.md) for ownership, commands, validation, migration boundaries, and offline-view behavior. The [offline demo](docs/workspace/demo.html) uses synthetic records only.

## Marketplace distribution

RhapsodIA is distributed from **one canonical `skills/` tree and one canonical `agents/` tree**. Platform-specific files contain metadata and routing only; they do not own copies of Skill or Agent content.

The repository deliberately does **not** keep a root Agent Plugins `plugin.json`. Agent Plugins 1.0 standardizes Skills and MCP servers, but not custom agents. Keeping that manifest at the repository root would force Copilot into Agent Plugins semantics and require a second `com.github.copilot/agents/` tree. Instead:

- GitHub Copilot uses `.github/plugin/plugin.json` and points directly at `agents/` and `skills/`;
- Cursor uses `.cursor-plugin/plugin.json` and points at the same canonical directories;
- Claude Code uses `.claude-plugin/` with the canonical `agents/` and `skills/`;
- OpenAI/ChatGPT/Codex uses `.codex-plugin/plugin.json` for the canonical Skills;
- generic Agent Plugins 1.0 clients use a generated portable package containing Skills/MCP only.

The canonical marketplace metadata lives in `marketplace/catalog.json`. Regenerate and verify host manifests with:

```text
python scripts/generate_marketplace_manifests.py
python scripts/generate_marketplace_manifests.py --check
python -m unittest tests.test_marketplace_manifests
```

Build the standards-based portable Agent Plugins artifact when needed:

```text
python scripts/build_portable_agent_plugin.py --output dist/agent-plugin/rhapsodia
```

`agents/` is the only source of custom-agent definitions. `com.github.copilot/agents/` is intentionally absent from the repository and guarded by tests.

See [docs/marketplace.md](docs/marketplace.md) for platform files, installation commands, capability differences, and the portability rationale.

## Full repository model

In the full RhapsodIA repository, the conceptual structure is:

```text
agents/                   # Canonical source custom-agent profiles
  *.agent.md

skills/
  <skill-name>/
    SKILL.md              # Main skill instructions and activation contract
    agents/               # Optional host metadata
    references/           # Supporting contracts/guidance
    scripts/              # Optional validators/helpers/packagers
    assets/               # Optional templates/assets
    evals/                # Optional scenarios/evaluation inputs

# Additional repository-level documentation, validation, benchmark,
# delivery, and governance artifacts may exist outside this distribution.
```

Each Skill is an independent reusable capability. Start from its SKILL.md and progressively load supporting resources only when the active workflow requires them.

The `agents/` directory is different: it contains operators around capabilities rather than copies of Skill instructions.

## RhapsodIA usage model

Typical full-repository workflows include:

- creating or improving Agent Skills;
- reviewing skill architecture and activation contracts;
- reproducibility, hardening, consistency, testing, and packaging;
- benchmark/harness execution and evidence review;
- product/delivery governance;
- technical planning and reconciliation;
- bounded repository implementation, debugging, testing, and validation;
- custom-agent design and multi-agent orchestration using native host capabilities.

A Skill remains the source of truth for its competency. An Agent should not duplicate an entire Skill merely to call it.

For the Mago/Magia/Nomia ecosystem, that separation is central:

```text
Nomia Skill  = product/delivery governance capability
Mago Skill   = technical planning/reconciliation capability
Magia Skill  = bounded repository execution/validation capability

Nomia Agent  = bounded operator around Nomia
Mago Agent   = bounded operator around Mago
Magia Agent  = bounded operator around Magia
Supervisor   = orchestration/promotion only; not a fourth domain capability
Analyst      = read-only isolated analysis/adversarial-review operator; no domain ownership
Verifier     = executable proof operator; verification-only writes, no production repair
Test Oracle  = reusable falsifiable proof capability
Perceptual   = optional semantic visual evidence capability
```

## RhapsodIA Agents

The Agent layer has a portable semantic contract plus a validated VS Code-first custom-agent adapter for coordinating the existing Nomia, Mago, and Magia Agent Skills through native subagent delegation.

It does not merge or fork those Skills and does not require an external orchestration runtime.

### Included package

```text
agents/
  rhapsodia-supervisor.agent.md
  rhapsodia-analyst.agent.md
  rhapsodia-verifier.agent.md
  rhapsodia-adhoc.agent.md
  rhapsodia-workspace.agent.md
  nomia.agent.md
  mago.agent.md
  magia.agent.md

docs/agents/
  ARCHITECTURE.md
  SOURCES.md
  contracts/
    rhapsodia-agent-system.json

scripts/
  install_agents.py
  validate_agents.py

tests/
  agent-scenarios.json
  test_install_agents.py
  test_validate_agents.py

MANIFEST.json
LICENSE
```

`agents/` is the canonical distribution source. It is intentionally **not** a VS Code discovery location.

The detailed agent architecture lives in [docs/agents/ARCHITECTURE.md](docs/agents/ARCHITECTURE.md). Host-specific evidence used to justify the VS Code adapter lives in [docs/agents/SOURCES.md](docs/agents/SOURCES.md). The portable source/build-time contract lives in [docs/agents/contracts/rhapsodia-agent-system.json](docs/agents/contracts/rhapsodia-agent-system.json).

### Required Skills

The target repository must already expose the current `nomia`, `mago`, `magia`, and `test-oracle-engineering` Agent Skills through one host-supported project skill root:

```text
.github/skills/<skill-name>/SKILL.md
.claude/skills/<skill-name>/SKILL.md
.agents/skills/<skill-name>/SKILL.md
```

Install each required Skill in exactly one supported root. Install the **complete Skill directory**, not only SKILL.md, because its references, scripts, assets, evals, and validators may be part of the capability contract.

This Agent distribution verifies the prerequisite but never copies or mutates those Skills.

### External supporting Agent Skills

Rhapsodia does not maintain a catalog of language, framework, security, database, cloud, testing, or other specialist skills. When a phase needs extra expertise, the Supervisor/accepted workflow expresses the need as a **semantic capability** and the active worker resolves a matching installed Agent Skill through the host's native discovery mechanism.

The canonical skill remains authoritative for the phase. A supporting skill cannot change lifecycle ownership, tools, write scope, acceptance criteria, handoff direction, approval policy, or stop conditions. Missing required capability blocks the affected unit; missing optional capability is recorded as `not-run`/degraded only when the workflow remains semantically valid.

This keeps external skills independently installable and replaceable. No external skill package name, repository path, vendor, model, or fixed mapping is required by Rhapsodia.

### Optional orchestration and perceptual Skills

`adaptive-workflow-orchestration` is optional. When installed, the Supervisor may use `workflow-plan/v1` for classic dynamic patterns and `workflow-plan/v2` for gated checkpoint convergence inside an already-resolved lifecycle phase. The canonical lifecycle remains functional without it and falls back to conservative single/serial execution.

`perceptual-validation` is optional. A plan may require it only when semantic visual equivalence is part of acceptance and the active host exposes image-capable or human review. Missing required perceptual capability blocks that gate; optional perceptual gates may remain `not-run`.

### Installation

Preferred deterministic installation:

```text
python scripts/install_agents.py --target <TARGET_REPOSITORY>
```

The installer copies eight native agent profiles and the self-contained optional capability-discovery Skill by default:

```text
agents/*.agent.md
    -> <TARGET_REPOSITORY>/.github/agents/*.agent.md
    -> <TARGET_REPOSITORY>/.github/skills/capability-discovery/{SKILL.md,scripts/,references/,VERSION,...}
```

Useful modes:

```text
python scripts/install_agents.py --target <TARGET_REPOSITORY> --dry-run
python scripts/install_agents.py --target <TARGET_REPOSITORY> --check
python scripts/install_agents.py --target <TARGET_REPOSITORY> --force
python scripts/install_agents.py --target <TARGET_REPOSITORY> --agents-only
```

- `--dry-run`: verify prerequisites and show the install plan without mutation.
- `--agents-only`: intentionally omit the optional installed `capability-discovery` Skill; native host selection remains the fallback, and `--check` should use the same flag.
- `--check`: verify installed profiles, the optional deployed discovery Skill (unless `--agents-only`), and required domain Skills plus Runtime Harness and Local Graph Engine and their session helpers.
- `--force`: replace differing installed agent or discovery-Skill files. Without it, differing files fail closed.

Manual installation is also valid: copy the eight profiles from `agents/` to `.github/agents/` in the target repository. For the optional discovery workflow, also install the **complete** `skills/capability-discovery/` directory in a host-recognized Skill root; without it, agents must use native host discovery and must not dereference repository `docs/` paths as runtime requirements.

After installation, open the target repository in VS Code with GitHub Copilot/agent support enabled and confirm that eight custom agents, four canonical domain Skills, Runtime Harness and Local Graph Engine are discovered. Any additional installed Agent Skills remain independently discoverable as supporting semantic capabilities; they do not need to be copied into Rhapsodia.

The user-facing entry points are **Rhapsodia Supervisor** for governed work and **Rhapsodia Adhoc** for direct work without orchestration. Rhapsodia Analyst, Nomia, Mago, and Magia are configured as subagents rather than normal user-selected modes; Analyst is domain-read-only with a private-maintenance exception and hidden from ordinary user selection.

### Runtime boundary

The deployed runtime requires only:

```text
.github/agents/
  rhapsodia-supervisor.agent.md
  rhapsodia-analyst.agent.md
  rhapsodia-verifier.agent.md
  rhapsodia-adhoc.agent.md
  rhapsodia-workspace.agent.md
  nomia.agent.md
  mago.agent.md
  magia.agent.md

<one supported skill root>/
  nomia/
  mago/
  magia/
  test-oracle-engineering/
  runtime-harness/
  local-graph-engine/
```

Beyond the required runtime/graph pair, additional supporting Agent Skills are optional runtime inputs discovered by the active host/worker when a semantic capability requires them; they are deliberately outside this fixed prerequisite set.

The portable JSON contract shipped in this repository is a **design/build-time validation contract**, not a runtime dependency that must be copied to every target repository.

At runtime:

- **Rhapsodia Supervisor** owns orchestration, owner resolution, bounded delegation, adaptive read-only work-unit synthesis, transition validation, cycle control, and terminal integration.
- **Rhapsodia Analyst** owns one isolated read-only analysis/adversarial-review unit and never owns canonical lifecycle state.
- **Rhapsodia Verifier** owns one independent executable proof unit, may write only verification artifacts, and never repairs production code or promotes checkpoints.
- **Nomia** owns one product/delivery-governance phase through the Nomia Skill.
- **Mago** owns one technical-planning or reconciliation phase through the Mago Skill.
- **Magia** owns one bounded implementation/validation phase through the Magia Skill.
- **Rhapsodia Workspace** owns requested derived catalogs/views, never source mutation.
- **Rhapsodia Adhoc** owns one direct authorized result through inline skill routing without multi-agent orchestration.

### Native-only runtime policy

Normal operation requires only native host capabilities:

- repository read/search;
- scoped editing in specialist workers;
- bounded command execution in specialist workers;
- native custom-agent/subagent invocation in the supervisor;
- an Analyst profile without edit/delegation tools; required execute access is limited to private runtime/graph maintenance and remains host-approval-gated;
- an explicit verifier profile with verification-only edit/execute authority plus the `test-oracle-engineering` Skill;
- native Agent Skills discovery.

The package does not require Orca, LangGraph, CrewAI, AutoGen, MCP, a provider-specific Agents SDK, or a custom orchestration service.

Knowledge from those systems may inform design patterns, but they are not runtime dependencies.

### Tool scoping

| Agent | Tools | Purpose |
|---|---|---|
| Rhapsodia Supervisor | `read`, `search`, `execute`, `agent` | Domain-read-only routing/delegation; execute only private memory helpers |
| Rhapsodia Analyst | `read`, `search`, `execute` | Domain-read-only analysis; execute only private memory helpers |
| Rhapsodia Verifier | `read`, `search`, `edit`, `execute` | Independent executable oracle proof; edit restricted to verification artifacts |
| Nomia | `read`, `search`, `edit`, `execute` | Governance artifacts and Nomia validators |
| Mago | `read`, `search`, `edit`, `execute` | Planning artifacts and Mago validators |
| Magia | `read`, `search`, `edit`, `execute` | Bounded implementation and execution proof |
| Rhapsodia Workspace | `read`, `search`, `edit`, `execute` | Requested derived catalogs/views plus private memory maintenance |
| Rhapsodia Adhoc | `read`, `search`, `edit`, `execute` | Direct authorized task and inline skills; no agent orchestration |

Workers intentionally do not receive the `agent` tool. Worker-to-worker recursive orchestration is excluded by the package design.

Tool availability is not equivalent to semantic authority: each worker remains bounded by its corresponding Agent Skill. All profiles first run the required session gate; a coarse execute tool is not a command allowlist or operating-system sandbox. Preserve native approvals.

### Governed lifecycle

The canonical governed lifecycle is:

```text
Nomia -> Mago -> Magia -> Mago -> Nomia
```

This is a lifecycle, not a requirement to replay every phase on every invocation. The supervisor may resume in the middle when canonical state and valid typed evidence establish the active phase.

A bounded Magia ADHOC task may bypass the governed lifecycle only when it is outside a governed board/package flow and the repository scope, intended behavior, protected paths, and proving check are explicit.


### Adaptive execution inside a lifecycle phase

The default remains one canonical worker. The Supervisor may decompose read-only evidence into Rhapsodia Analyst work units. Inside an accepted Magia gated-convergence plan it may additionally invoke Rhapsodia Verifier for independent executable proof. Nomia, Mago, and Magia are never used as a parallel writer pool. Any canonical production mutation, phase completion, or ecosystem handoff v3 remains owned by exactly one canonical worker; Verifier writes only explicit verification artifacts.

If safe parallel subagent scheduling is unavailable, the same analyst units run serially. No third-party orchestrator is installed as a fallback.

### Delegation and evidence-transfer contracts

Two different contracts intentionally coexist:

- `handoff/v1`: supervisor-to-worker **agent-control delegation**;
- ecosystem handoff v3: **Skill-owned evidence transfer** between Nomia, Mago, and Magia domains.

They are not synonyms.

The supervisor keeps orchestration ownership during native subagent delegation. It may inspect a validated ecosystem handoff v3, but it never generates, repairs, or rewrites that Skill-owned evidence contract.

### Routing and autonomy boundaries

The system is designed for **policy-bounded autonomy with human/external-authority escalation by exception**, not unlimited autonomy.

The Supervisor may continue an already-authorized low-risk transition when owner, authority, evidence, and validation are resolved.

It must stop or escalate when, for example:

- ownership or authority is unresolved;
- business-risk acceptance or a delivery commitment requires external governance authority;
- destructive, privileged, production, financial, identity/access, or externally communicative action lacks explicit authorization;
- material architecture, public-contract, data, security, sequencing, or user-behavior change crosses the active role boundary;
- canonical evidence conflicts;
- privacy/provenance lineage is insufficient;
- required validation cannot be performed truthfully;
- retry/re-entry/routing budgets are exhausted.

### Cycle and repair safety

The portable contract uses bounded routing rather than open-ended collaboration:

```text
max total subagent delegations: 24
max analyst work units per phase: 4
max parallel analyst work units: 4 (host permitting; otherwise serial)
max gated checkpoints per Magia phase: 4
max checkpoint repairs after initial candidate: 2
max adversarial Analyst reviews per checkpoint: 2
max Verifier proof units per candidate attempt: 1
max ordinary re-entries per canonical owner: 2
materially identical handoff/analyst/verifier repeats: 0
```

A re-entry requires new evidence, changed state/artifact, a completed repair, or a new authorization decision.

Repeated identical routing is an escalation condition, not a reason to keep prompting agents until one says `done`.

### Host configuration

No profile pins a model. Model selection remains under the active host/account/user configuration instead of creating a dependency on a model identifier that may change over time.

The package deliberately avoids global workspace instruction files such as AGENTS.md or `.github/copilot-instructions.md`. Mago/Magia/Nomia rules should apply when these agents/skills are active, not to every unrelated Copilot interaction in a repository.

VS Code is the primary native adapter format, checked structurally but not executed against a live editor/model for this release. The Skills and `agent-system-contract/v4` form the portable semantic core for OpenAI/ChatGPT, Codex, Claude, GitHub Copilot/VS Code, Cursor, Visual Studio, and other capable hosts. Hosts with different custom-agent discovery formats require an adapter that preserves the same authority, gate, state, and termination semantics.

A portable semantic contract does **not** by itself prove runtime parity on those hosts; unsupported adapters remain explicitly `adapter-required`.

### Validation and evidence

Validate the source package with an available Python 3 interpreter:

```text
python scripts/validate_agents.py --target .
python -m unittest discover -s tests -p "test_*.py" -v
```

The Agent-layer validator checks, among other things:

- exact eight-agent source set;
- frontmatter and tool boundaries;
- Supervisor allowlist, adaptive read-only fan-out, single-writer, and finite routing invariants;
- worker non-delegation;
- portable contract invariants;
- scenario coverage;
- manifest file-set/hash/size integrity;
- package hygiene;
- installer/documentation presence.

The installer can validate an actual target installation with:

```text
python scripts/install_agents.py --target <TARGET_REPOSITORY> --check
```

The scenario suite in this repository is **planned/structural evidence** until executed against a real model and host runtime. Static validation must not be reported as measured routing accuracy, runtime reliability, or proof of zero-HITL operation.

## Validation in the full RhapsodIA repository

Validation remains capability-specific in the full repository. Individual Skills may own their own scripts, references, evals, validators, package gates, benchmark evidence, or release rules.

There is intentionally no assumption that one command validates every RhapsodIA Skill.

The Agent-layer checks in this repository validate the integration boundary around Nomia/Mago/Magia; they do not replace the validators owned by those Skills.

## Third-party and adapted content

The full RhapsodIA repository may contain original, copied, adapted, derived, or conceptually inspired material under different source licenses and attribution requirements.

The repository-level policy is to preserve upstream notices and keep attribution close to the relevant Skill/resource. Known repository-level entries documented by the source README include:

- **skill-creator** includes OpenAI skill-creator content with the original Apache License 2.0 notice preserved by the full repository.
- **streamlit** is an original RhapsodIA skill built from and cross-referencing official Streamlit documentation and project sources; the upstream Streamlit repositories are Apache-2.0 licensed.
- **context-architect** is inspired by GitHub's `awesome-copilot` Context Architect agent; the upstream source is MIT licensed, Copyright GitHub, Inc.
- **skill-creator-juiced** is an original RhapsodIA orchestration skill conceptually related to skill-creator and maintains its own source/license notes.
- **karpathy-guidelines** is an original RhapsodIA skill inspired by public software-engineering guidance commonly associated with Andrej Karpathy.
- **decision-engine** is an original RhapsodIA skill conceptually inspired by JEV's structured decision approach.
- **llm-wiki-maintainer** is an original RhapsodIA skill that operationalizes and paraphrases the public `llm-wiki.md` pattern by Andrej Karpathy.
- Other Skills may carry upstream/adaptation notes in their own reference files.

Those packages are present only when they exist in this complete snapshot. Their local notices remain authoritative; this README does not replace package-specific attribution or licensing metadata.

The Agents in this repository are original RhapsodIA package content unless an included file states otherwise.

## Design inspirations for this update

The following research-derived patterns informed this update while creating **no runtime coupling** to the referenced systems:

- **Runtime-adaptive orchestration:** isolated execution contexts, pipeline and barrier semantics, adversarial verification, bounded loops, explicit resumability boundaries, and the principle that simple work should remain simple.
- **Checkpoint convergence:** small reviewable checkpoints, non-overridable gates, repair-before-progression, and accepted-feedback carry-forward.
- **Executable verification:** test oracles, independent verification, deterministic critical mechanics, and model-independent harness design.
- **Agent and evaluation architecture:** simple composable patterns, environment ground truth, evaluator separation, trace and evaluation evidence, and bounded approvals.

These patterns are adapted into RhapsodIA-specific, host-neutral contracts and execution semantics. Detailed source provenance, including the public Anthropic, OpenAI, and Shopify materials that informed the design, and the corresponding adaptation boundaries are documented in [docs/agents/SOURCES.md](docs/agents/SOURCES.md).

## License

Copyright (c) 2026 ginmp8

Unless otherwise stated in an included file, this distribution is licensed under the [Apache License 2.0](LICENSE).
The original [Premortem Analysis](skills/premortem-analysis/SKILL.md) skill is a first-party ginmp8 work separately licensed under [MIT](licenses/first-party/premortem-analysis-MIT.txt); it is not third-party content.

The Apache License 2.0 applies to prompts, agents, skills, scripts, examples, templates, and documentation created specifically for RhapsodIA when those artifacts do not declare another license.

In the full RhapsodIA repository, copied or adapted third-party content remains subject to its original license and notices and is not relicensed merely by inclusion in the repository.


## 0.3.0 (historical) — dual workflow architecture

RhapsodIA 0.3.0 keeps the package release at `0.3.0` while separating two internal control planes:

- `adaptive-workflow-orchestration` / `dynamic-workflow-plan/v1` for runtime-adaptive compile-to-workflow execution;
- `checkpoint-convergence` / `convergence-plan/v1` for reference-grounded checkpoint/gate progression.

Historical `workflow-plan/v1` and `workflow-plan/v2` remain compatibility surfaces. Internal contract versions are semantic and are not forced to match the package release.
