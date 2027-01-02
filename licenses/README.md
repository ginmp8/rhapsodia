# RhapsodIA legal texts and source attribution

## Source tree policy

All **96** skills keep their operational instructions, references, icons, scripts, and independent package metadata in `skills/`; original first-party license grants, third-party license grants, copyright notices, historical notices, vendored-component licenses and font OFL notices are centralized under `licenses/` or the repository's root `LICENSE`.

[skill-assets.json](skill-assets.json) records each skill's exact **original path, canonical file, Git blob identity and byte count**. This includes **22** previously local legal texts/notices in the established skills plus the already-centralized Matt Pocock MIT notice used by the seven original adaptations and the two review specialists split from Code Review. Byte-identical grants share one canonical file; unique copyright holders and package-specific notices remain distinct. No legal terms were rewritten by the relocation. An owner-requested follow-up identifies `ginmp8` as the copyright holder for original RhapsodIA work in the root Apache-2.0 `LICENSE` without changing Apache terms. The historical root LICENSE blob is preserved in the cleanup plan.

## Distribution contracts

- **Full-repository release:** `scripts/build_release_archive.py` includes root `LICENSE` and every canonical file under `licenses/`.
- **Portable Agent Plugins package:** `scripts/build_portable_agent_plugin.py` copies the source `skills/` as-is and includes root `LICENSE` and `licenses/`, keeping license texts outside individual skill folders.
- **Standalone skill ZIP:** `python scripts/package_skill.py --skill archify --output dist/archify.zip` works for any one of the 96 skills. It restores each original legal filename at its historical location inside the ZIP and includes a root Apache license for packages without their own `LICENSE`. The original exporter `scripts/package_attributed_skill.py` is a backwards-compatible alias.
- **Bare directory copy:** copying only `skills/<name>/` from this source tree is **not** a complete standalone redistribution unless the applicable original legal notices are included separately. Do not claim legal completeness for unvalidated host installers or copying workflows.

Archify's `renderers/shared/software-notices.mjs` is live executable code, not a standalone legal text, and continues to embed the exact original notices in generated artifacts by resolving the central files in source/plugin mode or the restored files in standalone mode.

## Canonical notice families

| Family | Canonical location |
|---|---|
| RhapsodIA Apache-2.0 license and ginmp8 copyright notice | `../LICENSE` |
| Apache-2.0 byte variant reused by Archify and Skill Creator | `third-party/archify-apache-2.0.txt` |
| Historical Archify/Cocoon AI MIT grant | `third-party/archify-historical-MIT.txt` |
| Distinct Archify package notices | `notices/archify.txt`, `notices/archify-review.txt`, `notices/archify-tuning.txt` |
| Archify third-party brands, vendor Pele and JetBrains Mono OFL | `notices/archify-third-party.md`, `third-party/pele-MIT.txt`, `third-party/JetBrainsMono-OFL.txt` |
| Local Graph MIT and shared third-party notices | `third-party/local-graph-MIT.txt`, `notices/local-graph-third-party.md` |
| Deep Research Suite MIT | `third-party/deep-research-suite-MIT.txt` |
| Original ginmp8 Premortem Analysis MIT | `first-party/premortem-analysis-MIT.txt` |
| Visual Code Intelligence distinct notice | `notices/visual-code-intelligence.txt` |
| Matt Pocock MIT notice shared by nine packages | `third-party/mattpocock-skills-MIT.txt` |

The central registry is the exhaustive per-skill mapping, not this illustrative family table.

## Deliberately retained inside skills

- `skills/streamlit/references/source-and-license.md`: an **operational source policy and workflow reference**, not a full license grant. It is consumed by Streamlit's skill and validator.
- `skills/archify/renderers/shared/software-notices.mjs`: **executable JavaScript** that embeds licensing content into rendered output; moving it would change code loading.
- Other unrelated repeated Mago/Magia/Nomia scripts, tests, icons and contracts: they are not legal texts and are outside this cleanup's scope.

**Context distinction:** a license file is not automatically loaded as model context merely by being present in a skill folder. This cleanup reduces duplicate source-tree bytes and improves attribution ownership, but does not claim a measured input-token reduction or a legal opinion.

## Verification and rollback

The move is pinned to the Git baseline and original blobs in `licenses/cleanup-plan-0.17.0.json`. The owner-requested LICENSE notice amendment is recorded separately; the Premortem Analysis MIT notice was moved without changing its bytes. Test scripts validate all 96 catalog identities, original notice bytes, restored standalone ZIP notices, portable-plugin legal content, deterministic archives and Archify distribution contracts. Rollback is the previous Git commit from the unchanged release branch, not deleting the central record without restoration.

## Video Transcript

The owner authorized reuse of their own [toolkit source](../skills/video-transcript/SOURCE.md)
for #82. The pinned toolkit tree contains no separate license or notice file,
and its README and tool documentation state no license. Public availability
alone grants no reuse rights. The registry applies the repository default to
this first-party contribution. No upstream license is inferred. The nine files
include synthetic tests and dependency pins. They bundle no third-party packages,
private transcripts or real video or channel references.

## UI Authoring reference sources

UI Authoring 0.2.0 and its standalone specialists `ui-surface-design` and
`ui-interaction-accessibility` are first-party RhapsodIA work under the
repository default `LICENSE`. Their design concepts were informed only by
verified read-only inspection of public workspaces; no upstream source code,
prompts, skills, assets, or scripts were copied, and no upstream scripts were
executed or installed. No third-party notice is added because no upstream
source bytes are reproduced.

Verified concept-level reference pins:

- `jakubkrehel/skills` (`main` `e52d6b0e8a73d7ada534e7db0130e9b2a3c4256c`), MIT.
- `Dammyjay93/interface-design` (`main` `2f9be3206855bcb2d1d0af262c8bae25cba6658d`), MIT.
- `ibelick/skills` (`main` `301548b627b2415413756e85203f1cd1d47b77b4`), MIT; `ibelick/ui-skills` (`main` `46e9834e109325a82659febd9ef28d1df5e5455f`), MIT.
- `emilkowalski/skills` (`main` `f5ea3bc7340940483154e298c5c30905bad43b94`), MIT.
- `nextlevelbuilder/ui-ux-pro-max-skill` (`main` `5e1febc244421e894ae354f2e8876978fda73977`), MIT.
- `21st-dev/skill` (`main` `1e6ac76b9a2f70eacda541bf017c5ac8cffa6ac2`), Apache-2.0.
- `nateherkai/scroll-craft` (`main` `75d81f744e83692add18cd7a8a8e078b8a887a579`), MIT.

**HOLD / do not reuse:** `transitions.dev` (license concerns unresolved),
`ClaudeKit` (license concerns unresolved), and `frontend-design-premium` (held
package). Knight's source census is incomplete; this records only the verified
concepts above and does not claim that all workspace sources were audited.
