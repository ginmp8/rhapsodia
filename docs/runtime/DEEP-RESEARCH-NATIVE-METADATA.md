# Deep Research native Codex metadata projection

This local projector adapts one pinned Deep Research Suite manifest for native Codex CLI discovery. It does not change the canonical skill manifest.

## Pinned inputs

- Canonical source: `skills/deep-research-suite/agents/openai.yaml`
- Authorized source revision: `f38839628e8224cae4d52823e4101198c1a51fbc`
- Authorized source SHA256: `f30252b5add48073dc259e41edbb68a926eec54b2ed7e611b267a1c81f1791cf`
- Native host: Codex CLI `rust-v0.180.0`, source commit `cc8ab2ea5654c15673ca3095fee461c88429a0c3`
- Host product definition: `codex-rs/protocol/src/protocol.rs`, `Product` enum

The canonical OpenAI plugin submission documentation requires `CHAT` and `CODEX` product values: [Plugin submission errors](https://developers.openai.com/plugins/deploy/submission-errors). The pinned Codex CLI host also accepts `CHATGPT`, `CODEX`, and `ATLAS`, including lowercase spellings. Those host values differ from the submission-facing manifest requirement, so the canonical source remains suitable for publication and remains byte-for-byte untouched.

## Projection behavior

Run from the repository root:

```sh
python3 -B scripts/project_deep_research_native_metadata.py \
  --input skills/deep-research-suite/agents/openai.yaml
```

The script accepts only the exact source SHA above or the exact projected SHA `ebec61ea1da01a342d1de7f383b4cda91b0043df7226d18d066e4427f08de800`. For the source input, it changes the single `  - CHAT` product line to `  - CHATGPT`; it preserves `CODEX`, `allow_implicit_invocation`, and all other bytes. Feeding the projected bytes back in returns the same bytes. Any other source, including an added `api` entry, a duplicate, a policy edit, or other content change, fails closed.

The input must be an explicitly named regular, non-symlink file no larger than 64 KiB. File reads require `O_NOFOLLOW`; platforms that do not provide it reject the input. Release CI runs the offline tests on Linux, and this does not claim Windows support. The projection is written to stdout only. Errors are generic and do not print input paths. The script has no YAML parser and does not install or execute the skill, edit a profile, or claim to change cloud behavior.

## Native fixture evidence and limits

The native `skills/list` synthetic fixture check against the pinned host showed:

- Invalid `CHAT` and `api` product entries could be enabled without an interface.
- A `CHATGPT`-only fixture was absent.
- `CODEX` and `CHATGPT` plus `CODEX` fixtures appeared with an interface.
- An empty control returned zero entries.

This projector preserves the existing `CODEX` value and maps only the pinned source's `CHAT` line, yielding the observed `CHATGPT` plus `CODEX` case. That fixture result is specific to the stated host version and synthetic inputs. The projector is limited to this one manifest; API metadata and every other skill are untouched.

An additional no-model control used the projector's exact output (SHA256
`ebec61ea1da01a342d1de7f383b4cda91b0043df7226d18d066e4427f08de800`)
and the byte-identical canonical input in separate inert project-local skill
fixtures. Native `skills/list` returned both names enabled, but only the
projected metadata had the `Deep Research Suite` display name/interface;
the canonical entry had no interface. The empty checkout had zero entries;
both checkouts had zero catalog errors. No active profile or account was
used. The [pinned parser](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/skills/src/metadata.rs)
and [pinned product enum](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/protocol/src/protocol.rs#L4414)
explain the difference. Six synthetic projector tests pass independently.
