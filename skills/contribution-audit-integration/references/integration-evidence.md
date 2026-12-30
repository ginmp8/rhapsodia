# Integration evidence semantics

## At a Glance

- **Purpose:** Fix the timestamp, cutoff, deduplication and non-integration distinctions that make a historical Git/PR integration receipt deterministic.
- **Load when:** Building a bundle, reading a receipt, or challenging a claim that a contribution was integrated by a historical cutoff.
- **Decision impact:** Prevents current ancestry, synthetic merge SHAs, topic-head publications, future events and incomplete provider evidence from becoming integration or deployment claims; fixes one-count code and fail-closed conflict rules.
- **Do not load when:** You only need raw local Git history collection; use `contribution-audit` and its authoritative `collect.py`.

## Timestamp model

- **Source commit time** (`source_time`): exact source commit object timestamp pinned from collection (for example the collector's committer date). Preserve author time separately when needed; do not substitute push or merge time.
- **Provider integration event time** (`event_time`): provider-recorded time of integration into the base, such as a merged PR or recorded base fast-forward. A fast-forward preserves ancestry but needs the contemporaneous provider event to establish historical movement.
- **Observation time** (`observed_at`): UTC time when this evidence bundle was observed/frozen. It is recorded separately and is not a substitute for either event time. A provider event timestamped after `observed_at` cannot have been observed yet and fails closed as `invalid`.
- **Cutoff:** explicit UTC instant; inclusion uses the inclusive comparison `time <= cutoff`. Naive or malformed timestamps are invalid and fail closed.

## Cutoff and evidence outcomes

| Evidence state | Code count | Integration count | Integration status | Event disposition |
|---|---|---|---|---|
| Contribution object dated before cutoff; provider integration event after cutoff with `complete` coverage | 1 | 0 | `excluded-by-cutoff` | `excluded-by-cutoff` |
| Contribution object before cutoff; genuine provider integration event at or before cutoff | 1 | 1 | `integrated` | `integration-included` |
| Contribution object dated after cutoff | 0 | 0 | `excluded-by-cutoff` | not included |
| No provider integration event | 1 | 0 | `unknown` (`no-provider-integration-evidence`) | none |
| Provider coverage incomplete or pinned integration fields missing (including an event after cutoff) | 1 | 0 | `unknown` | `unknown` |
| Only topic-head publication, synthetic PR merge with `merged=false` or current-ancestry evidence | 1 | 0 | `unknown` (`only-non-integration-evidence`) | `not-integration` |

A known future integration event is deliberately excluded at the cutoff only when provider coverage is `complete`; it is not the same as absent or incomplete provider evidence, which stays `unknown` regardless of event time. A contribution object before the cutoff may still count once in code while its later integration remains excluded or unknown. Provider events after `observed_at` are `invalid`, never excluded, integrated or counted.

## Deduplication and conflicts

- Deduplicate contribution objects by repository plus full SHA and events by globally qualified immutable event ID. Identical duplicates collapse and are counted once.
- A duplicate object or event whose pinned fields differ, especially contradictory `source_time` or `event_time`, fails closed as `conflicting`. Never select one timestamp silently.
- Repository+SHA deduplication for local collection belongs to `collect.py`; this specialist consumes its evidence and does not duplicate the collector.
- `current_state` is recorded only to show it was ignored for integration classification. Current ancestry at observation time is never historical proof of base membership at the cutoff.

## Non-integration evidence

- Separate topic-head publications update topic/PR head refs; they are not integration into the base.
- A synthetic PR merge SHA with `merged=false` is a test/preview merge candidate, not a provider-recorded integration.
- Current ancestry and fast-forward ancestry without a contemporaneous provider event do not establish historical branch movement.
- Merge objects demonstrate a merge when pinned by parents, but their object time does not replace a provider integration event time.

## Interpretation limits

- Whitespace normalization from the collector is a candidate only; `semantic_proof` is always false in this receipt. Inspect semantics separately.
- Never grade identities or infer claims from commit author/name/message fields; this contract rejects unsupported fields instead of accepting them as evidence.
- Never infer deployment from a merge, event, CI result or branch state. Deployment is outside this specialist.
- Missing evidence, partial coverage, denied/unavailable provider evidence and a required missing worker receipt are explicit `unknown`; never fabricate a substitute receipt or invocation.

## Acceptance boundary fixture

The regression fixture pins an existing two-parent contribution object with source time 2026-12-29T03:44:34Z and a provider-recorded base fast-forward event at 2026-12-30T15:58:39Z. At cutoff 2026-12-30T15:58:38Z only the integration event is excluded: code counts once, integration counts zero, and current ancestry is ignored. At cutoff 2026-12-30T15:58:39Z the integration is included once and code is still counted once. Three topic-head publications and a synthetic PR merge SHA with `merged=false` never count as integration.
