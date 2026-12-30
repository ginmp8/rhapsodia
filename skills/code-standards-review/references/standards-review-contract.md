# Standards Review Contract v1

Contract id: `code-standards-review/v1`. This is the direct standalone and
orchestrated handoff for the Standards axis.

## Inputs

Require pinned `scope` (`repository`, immutable `base`, candidate `head`, frozen
`diff_identity`), optional path filters/spec references, and the canonical
`input_digest` when supplied. The digest is sha256 over canonical JSON of the
normalized scope object: Unicode text, keys sorted, separators `,` and `:`, no
ASCII escaping, prefixed `sha256:`. If no digest is supplied, compute it from the
pinned scope with an ordinary local tool and state the method. Reject moving refs,
empty diffs, or mismatched digests. Recheck candidate HEAD before returning.

## Analysis rules

1. Documented repository rules and enforceable configs take priority.
2. Deterministic lint/type/test outputs are evidence, not fresh expert findings.
3. Advisory smells are limited to the linked smell baseline and must include a
   counterexample or acceptance reason. A smell is not a defect by itself.
4. Each finding includes rule citation (path/lines), hunk location, consequence,
   severity, reproducible trigger or code evidence, and corrective direction.
5. Do not include security findings, requirement-delta verdicts, deterministic PR
   grades, or fixes; route those to their owning skills.

## Result handoff

Return fields: `skill` (`code-standards-review`), `scope`, `input_digest`,
`result.status` (`complete`, `partial`, `blocked`, `unverified`), `result.report`
(bounded findings plus unrun checks and limits), and optional `result.findings`.
In orchestrated mode the orchestrator adds the distinct observed context receipt;
never fabricate session/trace identity here. Direct standalone results are valid
single-context output but do not establish combined two-axis coverage or host
independent-context support.

Stop conditions: no frozen scope/rule source or digest mismatch -> `blocked`;
inspection limited to only part of the scope -> `partial`; no normative repository
standards can be established -> `unverified`. Never approve, merge, post, push, or
rewrite history/specs.
