# PR Spec Delta Contract v1

Contract id: `pr-spec-delta-review/v1`. This is the direct standalone and
orchestrated handoff for the Spec axis.

## Inputs

Require pinned `scope` (`repository`, immutable `base`, candidate `head`, frozen
`diff_identity`), original requirement/issue text with source identity (path, URL,
or supplied text identifier), and the canonical `input_digest` when supplied. The
digest is sha256 over canonical JSON of the normalized scope object: Unicode text,
keys sorted, separators `,` and `:`, no ASCII escaping, prefixed `sha256:`. If no
digest is supplied, compute it from the pinned scope with an ordinary local tool
and state the method. Reject moving refs, empty diffs, mismatched digests, or
missing requirement text (`unverified`, not invented criteria).

## Classifications

Use one primary class per requirement/change unit, with quotes and source pointers:

- `implemented`: changed behavior satisfies the cited requirement text; state
  evidence limits and unrun checks.
- `missing`: requirement is in scope but absent from the frozen diff.
- `partial`: only part of the cited requirement is evidenced in the diff.
- `unrequested`: changed behavior is outside the supplied requirement text.
- `contradicted`: changed behavior conflicts with explicit requirement text.

Each finding includes requirement citation, hunk location, consequence, severity,
evidence or reproducible trigger, and corrective direction. Do not turn an
assumption into a requirement; record it as an ambiguity or open question. Do not
grade the PR or own deterministic history/dedup; reference `deterministic-pr-audit`
for that ownership and `audit-spec-implementation` for exhaustive reachable-behavior
and oracle coverage.

## Result handoff

Return fields: `skill` (`pr-spec-delta-review`), `scope`, `input_digest`,
`result.status` (`complete`, `partial`, `blocked`, `unverified`), `result.report`
(bounded delta findings with citations and unrun checks), and optional
`result.findings`. In orchestrated mode the orchestrator adds the distinct observed
context receipt; never fabricate session/trace identity here. Direct standalone
results are valid single-context output but do not establish combined two-axis
coverage or host independent-context support.

Stop conditions: no normative source -> `unverified`; no frozen scope or source
identity -> `blocked`; partial inspection -> `partial`. Never approve, merge, post,
push, rewrite history/specs, or copy sensitive code into public output.
