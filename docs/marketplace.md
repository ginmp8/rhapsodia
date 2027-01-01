# RhapsodIA Marketplace

## At a Glance

- **Purpose:** Explain RhapsodIA's plugin/marketplace installation and update commands for Copilot, Codex, Claude and Cursor, including the optional 0.13.0 Skill-based capability directory.
- **Load when:** Selecting a host's marketplace/install path, verifying which components ship to a host, or choosing a standalone agent installation instead of a plugin.
- **Decision impact:** Platform setup and declared component availability vary; `docs/` content is not a portable agent runtime dependency and host activation must be verified independently.

## Contents

- 0.20.2 Codex native skill metadata
- 0.20.1 stable release automation
- 0.19.1 Blood scanner coverage and fail-closed input handling
- 0.19.0 contribution audits and code review
- 0.18.0 deterministic PR audits
- 0.17.0 decision and review skills

- GitHub Copilot CLI
- OpenAI Codex / ChatGPT
- Claude Code
- Cursor
- Recommended Installation
- Updating RhapsodIA
- Pinning a Release
- Capability discovery in release 0.13.0


RhapsodIA can be consumed directly from its remote Git repository.  
A manual `git clone` is not required.

Repository:

```text
https://github.com/ginmp8/rhapsodia
```

Marketplace name:

```text
rhapsodia
```

Plugin name:

```text
rhapsodia
```

---

## 0.20.2 Codex native skill metadata

The [0.20.2 release](releases/0.20.2.md) adds the issue #78 Codex metadata projection. Canonical skills remain byte-identical to the pinned catalog; native no-model controls reported zero projected policy warnings.

## 0.20.1 stable release automation

The [0.20.1 candidate](releases/0.20.1.md) adds publication checks for the release ZIP and keeps all 92 skill packages unchanged.

## 0.20.0 graph and frontmatter

The [0.20.0 release](releases/0.20.0.md) includes Local Graph Engine 3.3.0 and a strict YAML test gate. The parser is confined to tests.

## 0.19.1 Blood scanner coverage and fail-closed input handling

The 0.19.1 candidate narrows secret scanner coverage to Blood sources and packages and reports explicitly selected unsupported or special-file inputs with bounded fail-closed behavior. It adds scanner regression tests without adding skills, capabilities, or dependencies. See the [0.19.1 candidate notes](releases/0.19.1.md). No tag or release publication is part of this candidate.

## 0.19.0 contribution audits and code review

The existing plugin exposes 92 skills from `skills/`. For historical evidence, choose `contribution-audit-integration` for branch or PR integration and `contribution-audit-delivery` for a build or deployment. For a frozen diff, use `code-standards-review` or `pr-spec-delta-review` directly. Combined `code-review` v0.2.0 needs both specialists and separate observed host contexts. Use `skill-orchestration-design` to design or redesign similar skill families, retaining direct specialist invocation. See the [release notes](releases/0.19.0.md) for migration and web application security coverage.

## 0.18.0 deterministic PR audits

The new [Deterministic PR Audit](../skills/deterministic-pr-audit/SKILL.md) v0.1.0 supplies a portable Agent Skill and a standard-library CLI. From the repository root, run `python scripts/deterministic_pr_audit.py --help` or invoke the skill-local script. The audit works offline with frozen JSON sources; live GitHub capture requires authenticated `gh`, and Git object inspections require a local clone containing the exact candidate SHA. Review the assertion plan once before scoring: checks and code references are not equivalent to semantic proof. See [release 0.18.0 notes](releases/0.18.0.md).

## 0.17.0 decision and review skills

RhapsodIA 0.17.0 distributes seven new Agent Skills in the canonical `skills/` directory: `grilling`, `grill-me` (an explicit alias), `grill-with-docs`, `domain-modeling`, `wayfinder`, `retro` and `code-review`. Installation uses the existing marketplace for each host; no separate sub-plugin is required. See the [usage guide](interview-and-decision-workflows.md) and [attributed source inventory](releases/0.17.0.md). Each skill includes its own `assets/icon.svg` and `agents/openai.yaml` icon paths, brand color and default prompt for ChatGPT/Codex UI; other hosts ignore those optional UI files and consume the same portable `SKILL.md`. Structural validation covers portable-core, OpenAI, Codex, Claude, Copilot and Cursor. When native skill-to-skill invocation is missing, the composed interview skills retain an inline capability-based fallback. Actual host installation and behavior still require independent validation.

All 92 source skills have legal metadata indexed outside their source folders in [licenses/skill-assets.json](../licenses/skill-assets.json). For a standalone skill, run `python scripts/package_skill.py --skill archify --output dist/archify.zip` (or any of the 92 skill names): the ZIP restores each required legal notice at its original relative filename. Existing `scripts/package_attributed_skill.py` remains a compatibility alias. The portable Agent Plugins builder includes `LICENSE` and the central `licenses/` directory. Do not distribute a bare skill folder without the applicable notice content.

To try the candidate release before merging, point a compatible host at the `release/0.17.0` ref where that host supports Git refs. The release is not published or tagged by this PR.

## GitHub Copilot CLI

### Add the marketplace

```bash
copilot plugin marketplace add ginmp8/rhapsodia
```

Track a specific branch:

```bash
copilot plugin marketplace add ginmp8/rhapsodia#main
```

Pin to a specific release:

```bash
copilot plugin marketplace add ginmp8/rhapsodia#v0.6.0
```

### List registered marketplaces

```bash
copilot plugin marketplace list
```

### Browse RhapsodIA

```bash
copilot plugin marketplace browse rhapsodia
```

JSON output:

```bash
copilot plugin marketplace browse rhapsodia --json
```

### Install RhapsodIA

```bash
copilot plugin install rhapsodia@rhapsodia
```

### List installed plugins

```bash
copilot plugin list
```

### Refresh the RhapsodIA marketplace

This refreshes the marketplace catalog:

```bash
copilot plugin marketplace update rhapsodia
```

Refresh all registered marketplaces:

```bash
copilot plugin marketplace update
```

`refresh` is also supported as an alias:

```bash
copilot plugin marketplace refresh rhapsodia
```

### Update RhapsodIA

```bash
copilot plugin update rhapsodia
```

Update all installed plugins:

```bash
copilot plugin update --all
```

### Disable RhapsodIA

```bash
copilot plugin disable rhapsodia
```

### Enable RhapsodIA

```bash
copilot plugin enable rhapsodia
```

### Uninstall RhapsodIA

```bash
copilot plugin uninstall rhapsodia
```

Aliases are also available:

```bash
copilot plugin remove rhapsodia
copilot plugin rm rhapsodia
```

### Remove the marketplace

```bash
copilot plugin marketplace remove rhapsodia
```

If plugins from the marketplace are still installed:

```bash
copilot plugin marketplace remove rhapsodia --force
```

`--force` also uninstalls plugins installed from that marketplace.

---

## OpenAI Codex / ChatGPT

The Codex CLI can register, inspect, refresh, and remove marketplace sources.

Plugin installation is currently performed through the Plugins browser rather than a `codex plugin install` CLI command.

### Add the marketplace

```bash
codex plugin marketplace add ginmp8/rhapsodia
```

Track `main` explicitly:

```bash
codex plugin marketplace add ginmp8/rhapsodia --ref main
```

Pin to a release:

```bash
codex plugin marketplace add ginmp8/rhapsodia --ref v0.6.0
```

A full Git URL can also be used:

```bash
codex plugin marketplace add https://github.com/ginmp8/rhapsodia.git
```

### List marketplaces

```bash
codex plugin marketplace list
```

### Refresh the RhapsodIA marketplace

```bash
codex plugin marketplace upgrade rhapsodia
```

Refresh every configured marketplace:

```bash
codex plugin marketplace upgrade
```

### Install RhapsodIA

Start Codex:

```bash
codex
```

Then open the plugin browser:

```text
/plugins
```

Select:

```text
RhapsodIA
```

and choose:

```text
Install plugin
```

The same marketplace can also be browsed from the ChatGPT desktop app through the Plugins Directory.

### Remove the marketplace

```bash
codex plugin marketplace remove rhapsodia
```

### Repository-level enable/disable

For repository-local control, use `.codex/config.toml`:

```toml
[plugins."rhapsodia@rhapsodia"]
enabled = true
```

Disable it with:

```toml
[plugins."rhapsodia@rhapsodia"]
enabled = false
```

---

## Claude Code

### Add the marketplace

```bash
claude plugin marketplace add ginmp8/rhapsodia
```

Track a specific branch:

```bash
claude plugin marketplace add ginmp8/rhapsodia#main
```

Pin to a release:

```bash
claude plugin marketplace add ginmp8/rhapsodia#v0.6.0
```

A full Git URL can also be used:

```bash
claude plugin marketplace add https://github.com/ginmp8/rhapsodia.git
```

### List marketplaces

```bash
claude plugin marketplace list
```

### Install RhapsodIA

User scope:

```bash
claude plugin install rhapsodia@rhapsodia
```

Explicit user scope:

```bash
claude plugin install rhapsodia@rhapsodia --scope user
```

Project scope:

```bash
claude plugin install rhapsodia@rhapsodia --scope project
```

Local repository scope:

```bash
claude plugin install rhapsodia@rhapsodia --scope local
```

### Add the marketplace and install interactively in one step

Inside a Claude Code session:

```text
/plugin install rhapsodia --marketplace ginmp8/rhapsodia
```

### List installed plugins

```bash
claude plugin list
```

### Show RhapsodIA details

```bash
claude plugin details rhapsodia
```

### Refresh the marketplace catalog

```bash
claude plugin marketplace update rhapsodia
```

Refresh every marketplace catalog:

```bash
claude plugin marketplace update
```

> Refreshing every marketplace catalog does not automatically mean every installed plugin is upgraded.

### Update RhapsodIA

```bash
claude plugin update rhapsodia@rhapsodia
```

### Disable RhapsodIA

```bash
claude plugin disable rhapsodia@rhapsodia
```

### Enable RhapsodIA

```bash
claude plugin enable rhapsodia@rhapsodia
```

### Uninstall RhapsodIA

User scope:

```bash
claude plugin uninstall rhapsodia@rhapsodia
```

Project scope:

```bash
claude plugin uninstall rhapsodia@rhapsodia --scope project
```

Local scope:

```bash
claude plugin uninstall rhapsodia@rhapsodia --scope local
```

### Remove unused plugin dependencies

```bash
claude plugin prune
```

### Remove the marketplace

```bash
claude plugin marketplace remove rhapsodia
```

---

## Cursor

> `agent` is the current primary Cursor CLI command.  
> `cursor-agent` remains available as a backward-compatible alias.

### Add the marketplace

```bash
agent plugin marketplace add https://github.com/ginmp8/rhapsodia
```

Using the legacy-compatible CLI name:

```bash
cursor-agent plugin marketplace add https://github.com/ginmp8/rhapsodia
```

### Track a specific Git ref

```bash
agent plugin marketplace add --git-ref main https://github.com/ginmp8/rhapsodia
```

Pin to a release:

```bash
agent plugin marketplace add --git-ref v0.6.0 https://github.com/ginmp8/rhapsodia
```

### List marketplaces

```bash
agent plugin marketplace list
```

### Refresh RhapsodIA

```bash
agent plugin marketplace update rhapsodia
```

### Remove the marketplace

```bash
agent plugin marketplace remove rhapsodia
```

### Install RhapsodIA

Cursor does not currently provide a supported non-interactive equivalent to:

```text
agent plugin install rhapsodia
```

Start Cursor Agent:

```bash
agent
```

Then open plugin management:

```text
/plugin
```

Open the marketplace, select **RhapsodIA**, and install it.

Alternatively, use the Cursor IDE:

```text
Settings
→ Plugins
→ RhapsodIA
→ Install
```

For plugins published in Cursor's public marketplace, the editor also supports:

```text
/add-plugin
```

### Team Marketplace

For an organization-wide marketplace:

```text
Cursor Dashboard
→ Plugins & MCPs
→ Team Marketplaces
→ Add Marketplace
→ Import from Repo
```

Repository:

```text
https://github.com/ginmp8/rhapsodia
```

Enable **Auto Refresh** if the marketplace should automatically re-index changes pushed to its tracked GitHub branch.

---

## Recommended Installation

### GitHub Copilot

```bash
copilot plugin marketplace add ginmp8/rhapsodia
copilot plugin install rhapsodia@rhapsodia
```

### OpenAI Codex

```bash
codex plugin marketplace add ginmp8/rhapsodia
codex
```

Then:

```text
/plugins → RhapsodIA → Install plugin
```

### Claude Code

```bash
claude plugin marketplace add ginmp8/rhapsodia
claude plugin install rhapsodia@rhapsodia
```

### Cursor

```bash
agent plugin marketplace add https://github.com/ginmp8/rhapsodia
agent
```

Then:

```text
/plugin → RhapsodIA → Install
```

---

## Updating RhapsodIA

### GitHub Copilot

```bash
copilot plugin marketplace update rhapsodia
copilot plugin update rhapsodia
```

### OpenAI Codex

```bash
codex plugin marketplace upgrade rhapsodia
```

Then use the Plugins browser when an installation/update action is required.

### Claude Code

```bash
claude plugin marketplace update rhapsodia
claude plugin update rhapsodia@rhapsodia
```

### Cursor

```bash
agent plugin marketplace update rhapsodia
```

For Team Marketplaces hosted on GitHub, **Auto Refresh** can keep the marketplace index synchronized with the configured branch.

---

## Pinning a Release

Use release pinning when reproducibility is more important than automatically following the latest marketplace version.

### Copilot

```bash
copilot plugin marketplace add ginmp8/rhapsodia#v0.6.0
```

### Codex

```bash
codex plugin marketplace add ginmp8/rhapsodia --ref v0.6.0
```

### Claude Code

```bash
claude plugin marketplace add ginmp8/rhapsodia#v0.6.0
```

### Cursor

```bash
agent plugin marketplace add --git-ref v0.6.0 https://github.com/ginmp8/rhapsodia
```

For normal installations that should follow the latest RhapsodIA release, track the default branch instead of pinning a release tag.
## Capability discovery in release 0.13.0

The optional `capability-discovery` Skill is distributed through the `skills/` component of host plugin installations. Its instructions and read-only script live in the same Skill package, not under `docs/`. The independent VS Code/Copilot `scripts/install_agents.py` copies that Skill by default with the eight agents; `--agents-only` omits it deliberately. Agents must fall back to native Skill discovery when it is unavailable. A plugin manifest advertising `skills/` does not independently prove successful runtime activation; verify in each host.

## Offline skill distribution for OpenCode and Hermes

From a reviewed, clean Git checkout on Linux, choose a new directory under an
existing trusted parent outside the repository. The Linux-only build produces a cross-platform tree for remote distribution.
It requires Git, Python's
standard library and atomic no-replace rename support. It reads working bytes
of tracked package files and restores each skill's legal assets.

```sh
python3 -B scripts/build_skill_distribution.py build --output /tmp/rhapsodia-release
python3 -B scripts/build_skill_distribution.py verify --output /tmp/rhapsodia-release
```

Build and verify reject staged or unstaged changes to tracked skills, legal
assets and the catalog. Before release, independently verify HEAD against the
approved Git ref, verify the exact tree against that checkout and compare the
printed SHA-256 of `manifest.json` with the independently trusted release digest.
The manifest covers every payload file including `skills/index.json`.

- **[OpenCode](https://opencode.ai/docs/skills/)** — After approval, publish the
  tree at an immutable release URL `BASE`. Explicitly configure each intended
  V2 profile with `{"skills":["https://example.org/releases/<version>/skills/"]}`
  using the actual release URL. The catalog at `BASE/skills/index.json` lists
  paths relative to `BASE/skills/<name>/` on the same origin. The release version
  plus a per-skill content digest signals a cache refresh. This field provides
  no cryptographic enforcement. Native qualification is pending.
- **Hermes** — After separate approval, publish the same verified tree to the
  default branch of a release-owned GitHub tap. Hermes (23aa1618) discovers
  `skills/<name>/SKILL.md` and traverses that directory, skipping dotfiles.
  Root notices are not inherited. The tap follows the default branch without
  tag pinning. Keep community scanning enabled and honor scanner decisions.

These commands do not publish, install, or configure either host.

For the local OpenCode candidate, pass `--opencode` to both build and verify
with a separate output directory. This projects explicit invocation metadata
before computing skill and manifest hashes. The default tree retains canonical
skill bytes. Do not infer Hermes behavior from the OpenCode projection.
The Linux exchange helper is isolated from these commands.
