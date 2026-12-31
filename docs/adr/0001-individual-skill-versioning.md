# Retain individual skill release versioning

Status: Accepted and finalized by owner Glauber on 2026-12-31.
Authority: [GitHub #81, comment 8262846566][owner].

## Context

RhapsodIA already uses a package-root `VERSION` containing SemVer and a matching
`CHANGELOG.md` for individual skill releases. The repository release and internal
contract/schema identities are independent. The question was whether to relocate
the skill release identity into `SKILL.md` frontmatter or `agents/openai.yaml`.

The [Agent Skills specification][spec] permits optional string-valued metadata;
its `metadata.version` example is a convention, not a required release mechanism.
It distinguishes discovery metadata from activated instructions and describes
loading the entire skill file on activation, without a universal 100-line cutoff.
[OpenCode V2 loading][opencode] inserts the Markdown body without frontmatter.
[OpenAI's documentation][openai] describes reading full `SKILL.md` instructions
after selection and an optional `agents/openai.yaml` for appearance/dependencies,
without a generic skill release-version contract. [Claude Code's documentation][claude]
likewise describes loading a skill's body when used. These are documented loading
contracts, not proof of every host's installed behavior or model-selected preview.

The pinned public Codex source also distinguishes specific paths:

- [`render.rs:23-29`][cap] sets the main skill prompt cap to 8,000 UTF-8 bytes;
  [`render.rs:1290-1296`][truncate] truncates at a character boundary.
- [`extension.rs:449-494`][extension] applies that truncation to selected main
  prompts and emits a warning when truncated.
- [`host_prompt.rs:81-100`][host] applies it conditionally to agent-plugin skills;
  the other branch retains the contents.
- [`tools/read.rs:574-612`][pagination] paginates serialized responses with a
  continuation cursor; [`tools/mod.rs:60-62`][response] sets the response maximum to
  512 KiB. This is separate from main-prompt truncation.

These observations refer to `codex-rs/ext/skills/src/` at commit
`cfbdbdcc4a6308425c91e70d30fca332f1bdd530`, not all Codex loading paths or proof
that the installed client runs those bytes. Byte limits, pagination and previews
do not establish a universal physical-line limit.

Anthropic's official authoring guidance provides independent support for guarding
against partial reads of supporting references. In [Avoid deeply nested
references][anthropic-nesting], it explains that Claude may preview nested
references with commands such as `head -100` and recommends direct links from
`SKILL.md`. In [Structure longer reference files with a table of
contents][anthropic-toc], it recommends a TOC at the top of reference files over
100 lines so partial reads reveal their scope. This concerns supporting-reference
navigation, not `SKILL.md` discovery or activation, and establishes no universal
100-line loading cutoff.

RhapsodIA's existing [Creator Juiced][creator-context] and [Booster][booster-context]
policies reserve the first 100 physical lines of `SKILL.md` for the control plane.
Their [Creator][creator-check] and [Booster][booster-check] validators count the
existing header, including YAML frontmatter. This is an empirical risk mitigation
and authoring budget for bounded context exposure, not a universal harness cutoff
or an assertion that all harnesses count frontmatter. Adding a conventional
`metadata.version` entry costs one physical line when a metadata mapping exists,
two when absent, without adding activation guidance. No effect on activation has
been measured; line cost alone does not demonstrate an activation regression.

Both context-loading contracts also already require a semantic preview and a
heading-derived navigation map within the first 40 lines of editable supporting
Markdown over 100 physical lines. The official guidance supports the existing
empirical mitigation; it supplies no measured activation impact and does not
change this decision.

## Decision

Retain each skill's package-root `VERSION` (SemVer) and matching `CHANGELOG.md` as
the canonical release identity under the existing [versioning contract][version-contract]
and [validator][version-check]. Keep the repository release independent, as in
[Versioning](../VERSIONING.md). This records the approved no-change decision and
introduces no new package requirements.

Do not add `metadata.version` merely to relocate release versioning, select
`agents/openai.yaml` as its source, or migrate/refactor Creator Juiced, Booster or
existing skills for this purpose. The versioning migration candidate is rejected;
the broader #81 initiative remains open.

## Options

- **Retain `VERSION` plus `CHANGELOG.md` — chosen.** Preserves established release
  tooling and the early control-plane budget.
- **Use `SKILL.md` metadata — rejected.** Allowed by the specification, but adds
  header cost and would require coordinated validator, publishing and workflow
  migration without demonstrated user value.
- **Use `agents/openai.yaml` — rejected.** An optional host sidecar has no
  documented generic release-version semantics in the cited OpenAI documentation.

## Consequences

Maintainers continue the existing individual release workflow; consumers read
`VERSION` rather than relying on frontmatter or a host sidecar for release identity.
Version information remains outside the skill control plane. There are no skill,
version, changelog, manifest or release changes associated with this ADR, and no
measured activation benefit is claimed.

## Revisit triggers

Revisit only with material new compatibility requirements or measurable evidence
of user value, including reproducible host/version/loading-path evidence. A
permitted metadata field or an isolated bounded preview alone is insufficient.

## Sources

Official pages verified on 2026-12-31; Codex links are pinned to the commit above.
Local contracts and validator source were inspected at repository base
`c7183d179f4479889ca365c18b439791960c75cf`.
The Anthropic guidance and both context-loading contracts were rechecked for this
follow-up at ADR PR #84 head `947a2a9c19f2506e2e7a1792d88b2e64d6ab8e78`.

[owner]: https://github.com/ginmp8/rhapsodia/issues/81#issuecomment-8262846566
[spec]: https://agentskills.io/specification
[opencode]: https://opencode.ai/docs/skills/#loading
[openai]: https://learn.chatgpt.com/docs/build-skills
[claude]: https://code.claude.com/docs/en/skills
[anthropic-nesting]: https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices#avoid-deeply-nested-references
[anthropic-toc]: https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices#structure-longer-reference-files-with-a-table-of-contents
[cap]: https://github.com/openai/codex/blob/cfbdbdcc4a6308425c91e70d30fca332f1bdd530/codex-rs/ext/skills/src/render.rs#L23-L29
[truncate]: https://github.com/openai/codex/blob/cfbdbdcc4a6308425c91e70d30fca332f1bdd530/codex-rs/ext/skills/src/render.rs#L1290-L1296
[extension]: https://github.com/openai/codex/blob/cfbdbdcc4a6308425c91e70d30fca332f1bdd530/codex-rs/ext/skills/src/extension.rs#L449-L494
[host]: https://github.com/openai/codex/blob/cfbdbdcc4a6308425c91e70d30fca332f1bdd530/codex-rs/ext/skills/src/host_prompt.rs#L81-L100
[pagination]: https://github.com/openai/codex/blob/cfbdbdcc4a6308425c91e70d30fca332f1bdd530/codex-rs/ext/skills/src/tools/read.rs#L574-L612
[response]: https://github.com/openai/codex/blob/cfbdbdcc4a6308425c91e70d30fca332f1bdd530/codex-rs/ext/skills/src/tools/mod.rs#L60-L62
[creator-context]: ../../skills/skill-creator-juiced/references/context-loading-contract.md
[booster-context]: ../../skills/skill-booster/references/context-loading-contract.md
[creator-check]: ../../skills/skill-creator-juiced/scripts/juiced_quality_gate.py
[booster-check]: ../../skills/skill-booster/scripts/validate_skill_booster.py
[version-contract]: ../../skills/skill-creator-juiced/references/versioning-contract.md
[version-check]: ../../skills/skill-creator-juiced/scripts/validate_skill_version.py
