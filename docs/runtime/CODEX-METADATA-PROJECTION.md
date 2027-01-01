# Offline Codex skill metadata projection

Issue #78 ships as a Codex-only projection in RhapsodIA 0.20.2, using the
unchanged skill catalog pinned from RhapsodIA 0.20.1.
Canonical `skills/*/agents/openai.yaml` files remain the source of truth. The
projector preserves API intent in those files, maps the pinned `CHAT` entries
to `CHATGPT` for Codex, and omits the pinned unsupported `api` product items.
It does not add scope or change `allow_implicit_invocation`.

## Materialize an isolated catalog

Run from the repository root and choose an output path that does not exist yet.
The helper checks the complete pinned metadata inventory before making that
directory, then writes only under the new output directory:

```sh
python3 -I -S -B scripts/project_codex_skill_metadata.py \
  --catalog-root "$PWD" \
  --output-dir /tmp/rhapsodia-codex-stage-0.21.0
```

The result contains the full `skills/` catalog so the host can discover every
skill. The 0.20.2 catalog contained 92 skills and 2,844 files. The 0.21.0
candidate adds `VERSION` and `CHANGELOG.md` for `security-and-governance-review`,
twelve UI Authoring files (six direct-authoring files from #89 and six orchestration contract, helper, eval, test, and source files from #83), seven files each for `ui-surface-design` and `ui-interaction-accessibility`, nine Video Transcript files, one new oracle test and two new graph tests.
The catalog now contains 2,884 files across 96 skills. The 86 pinned `openai.yaml`
metadata files are projected and all other files are copied byte-for-byte.
The helper rejects an existing output directory, source or output symlinks,
catalog count drift, any source metadata digest outside the fixed
source-owned manifest, and any nonmetadata byte drift against the pinned full
catalog digest. API-only product lists are refused rather than becoming empty. It never writes to the canonical source tree and does
not install globally or inspect user/authentication files.

For one metadata file, the existing stdout-only interface remains available:

```sh
python3 -I -S -B scripts/project_codex_skill_metadata.py \
  --host codex \
  --input skills/api-resource-security/agents/openai.yaml
```

## Fixed manifest and validation receipt

`scripts/codex_metadata_manifest.json` is the source-owned inventory. The
projector checks its complete SHA-256 before loading any entry, so changing
the manifest cannot grant authority to new files. The manifest and helper are
stdlib-only.

The source-bound validation receipt supplied for issue #78 recorded native
no-model Codex app-server `skills/list` controls of: empty catalog, 0 skills;
canonical catalog, 92 skills, 18 native interfaces, and 68 policy warnings;
projected catalog, 92 skills, 86 native interfaces, and 0 policy warnings.
The projected response changed 68 interfaces. Both catalog packages contained
2,844 files. Independent canonical metadata hashes matched all 86 pinned
source entries. This repository validation does not call a model or claim a
new live-host run.

Run the local regression suite with:

```sh
python3 -I -S -B -m unittest discover -s tests -p 'test_project_codex_skill_metadata.py'
```

The tests check catalog and metadata counts, all 86 source and projected
digests, manifest tampering, unknown inputs, the existing Deep Research
projection, and isolated materialization safety. These checks fail when the
pinned source surface or expected full-catalog shape drifts.

## Additional native negative controls

On the exact materialized candidate, the same isolated local Codex CLI 0.180.0
reported 92 skills, 86 interfaces, zero catalog errors and zero product warnings;
only the 68 pinned metadata files differed from the canonical 2,844-file
catalog. The native response SHA-256 was
`8ceaf16b9bd5ca895d030c1f566b965793dab61e1e7fbdff67471aee72553a95`.

Four independent inert synthetic policies established the behavioral boundary:
CHATGPT-only was absent from Codex discovery; CODEX with explicit
`allow_implicit_invocation: false` remained discoverable but absent from
the local debug-rendered prompt input; CODEX with implicit invocation enabled
was present; an invalid API-only enum produced a loader warning and fell back
to implicit visibility. The projector therefore refuses API-only transformations
that would create an empty product list, even though none are in the pinned
release. No account, model request, actual tool invocation, or global
installation was used. These controls do not imply cloud or third-party
harness behavior.
