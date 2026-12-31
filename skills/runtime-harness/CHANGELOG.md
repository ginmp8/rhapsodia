# Changelog

## 1.3.2 - Unreleased

- Check automatic skill paths before probing directories. Recheck registered roots before inventory and resource access, including runtime state after initialization. Preserve 1.3.1 snapshot compatibility.

## 1.3.1 - 2026-12-30

- Fix stale skill catalogue reuse when immediate child additions share a directory timestamp. Add a bounded, nonrecursive child name/type fingerprint; timestamp-only snapshots require explicit reinitialization. No additional authority or recursive hot-path discovery.

## 1.3.0 - 2026-10-16

Same-release clarification in RhapsodIA 0.11.0: Clarify cumulative runtime/graph purpose in the first-load skill and managed native-host guidance; require useful verified reuse rather than ritual calls. No CLI, snapshot or permission contract changes.

Add required Rhapsodia agent-session adapter, independent explicit opt-outs, private graph bootstrap, clarified ownership and maintenance-only host guidance. Standalone registry and immutable snapshot contracts remain compatible.

## 1.2.0 - RhapsodIA 0.8.0

Add tool/proof-pinned capability observations, typed discovery attempts and bounded
strategy statistics, content-bound delta handoffs with complete fallback, and the
2026-07-28 read-only stdio MCP profile with private discovery/list cache hints.
Preserve 1.1.0 snapshot reading, v1 queries/full handoffs, legacy MCP initialization,
local-only operation and all domain/verification authority boundaries.


## 1.1.0 - RhapsodIA 0.7.0

- Make bootstrap minimal: eagerly record only the running Python plus bounded skill/agent catalogs.
- Add lazy arbitrary-tool discovery through `ensure tool://<id>` with PATH/PATHEXT search only.
- Add negative caching bound to search-space fingerprint and TTL instead of invalidating the whole runtime on PATH changes.
- Add `observe-tool` for an already-found executable and `observe-resource` for stable reusable files inside approved roots.
- Merge new observations into the latest immutable snapshot so agents share discoveries without lost updates or direct state edits.
- Add `resource://` lookup and handoff pinning with live content hashes and changed-since-observed diagnostics.
- Keep query/MCP read-only; discovery/publication remains available only to callers that already hold execution/write authority.
- Remove mutable PATH and Git HEAD from global runtime scope to avoid unnecessary whole-registry refreshes.
- Extend graph export with Resource membership while keeping Local Graph Engine optional.
- Update all seven agent profiles and native instruction adapters for bounded autonomous discovery/sharing.

Independent skill version 1.1.0; RhapsodIA package release remains 0.7.0.

## 1.0.0 - RhapsodIA 0.7.0 development baseline

- Initial immutable local environment snapshot, exact logical URI queries, compact runtime handoffs, host adapters, optional read-only MCP and GraphPatch export.
