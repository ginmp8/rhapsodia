# Changelog

## 1.0.5 - 2027-01-01
- Hardened the bounded live-captions HTTP session so response `Set-Cookie` values are never persisted or resent; caller-supplied `cookies` kwargs or `Cookie` headers are rejected before transport and left unmutated.
- Added a synthetic real-`requests` adapter regression test on `.invalid` endpoints proving a `Set-Cookie` response is not retained, the next ordinary request sends no cookie, both responses remain usable, and caller cookie material is unchanged.
- Preserved the existing consent/redirect restriction stop boundary and offline import behavior.

## 1.0.4 - 2027-01-01
- Added a fail-closed live-captions stop boundary in the bounded HTTP session used by `fetch`: redirects are disabled (`allow_redirects=False`) and any 3xx/`Location` redirect, HTTP 401/403/407/429/451 response, or consent/access-barrier marker is rejected before the response is returned to the pinned `youtube-transcript-api` 1.2.6 client.
- Consent-marker detection normalizes HTML entities, JS/Unicode escapes, percent escapes, comments/tags, and whitespace, preventing the dependency's CONSENT-cookie synthesis and second GET; no cookie synthesis, retry, or alternate route is attempted after a barrier.
- Added synthetic fake-dependency tests proving exactly one attempted request with zero cookie/subsequent requests for plain, escaped/normalized consent markers, redirects, and HTTP restrictions, while an ordinary public response still succeeds unchanged.

## 1.0.3 - 2027-01-01
- Evaluated a standard-library Windows `msvcrt` locking adapter and kept writes fail-closed: `msvcrt` alone cannot preserve `O_NOFOLLOW` opens, junction/reparse-point boundaries, portable title aliases, or verified lock semantics, and no native Windows CI gate exists.
- Added a POSIX lock backend prerequisite adapter requiring `fcntl.flock` and `O_NOFOLLOW`, plus deterministic synthetic Windows/msvcrt tests proving no msvcrt call and no archive/lock state is created; read-only commands remain usable without `fcntl`.
- Documented the counterproof and explicit missing native Windows CI gate in `references/cli.md`; no cross-platform dependency or fake Windows qualification was added.
- Tightened the unsupported-platform guarantee to guarded public CLI write operations and documented that internal publication helpers (`save_captions`, `_publish_record`, `_write_metadata_locked`) require a caller-held `video_lock`; these helpers now also check the POSIX lock backend explicitly so direct internal publication cannot create archive state without `fcntl` (new regression test proves no archive creation while valid POSIX behavior is unchanged).

## 1.0.2 - 2027-01-01
- Parser normalizes CSS `!important` whitespace in style declarations, rejecting cues such as `display:none ! important`, and checks visibility across ancestors.
- Panels inside closed `<details>` elements (or with closed `<details>` ancestors around cues) are rejected; open `<details>` remains accepted because hidden state is not inferred without proof.
- Access-restriction detection includes HTTP 451 and response status metadata; metadata restriction during `fetch` exits nonzero without retry or subsequent access.
- Added synthetic regressions for spaced-important CSS hiding, closed/open details visibility, and 451 metadata restrictions while preserving all prior tests and eight-chapter/escaping coverage.

## 1.0.1 - 2027-01-01
- Parser rejects hidden panels/ancestors/cue content, password fields, ARIA-only orphan textboxes, missing headers/forms/headings, duplicate headings, and orphan/unnamed buttons.
- Panel import rejects conflicting declared video IDs and other conflicting declared metadata.
- Archive import validates ISO retrieval timestamps, same-video source URLs, and coherent completeness declarations; conflicting metadata files/symlinks are rejected.
- Import/export metadata lookup supports both `<video-id>/video.json` and `<language>/video.json` beside captions, with conflict and symlink validation.
- Cache hits reject different content for the same video/language instead of silently returning stale transcripts.
- Cached `fetch` is fully offline without title metadata requests; access restrictions stop with nonzero status and no retries.
- Locking fails closed where POSIX `fcntl` is unavailable; docs identify the direct Python entrypoint and OS support.

## 1.0.0 - 2027-01-01
- Recovered issue #82 as a portable skill with CLI-first archive and official visible transcript panel import.
- Added strict local HTML Transcript panel parsing: unique bounded panel/body, nested-header form validation, entity-safe cue text, duplicate/malformed/truncated cue rejection, and no Recommendations or orphan-text leakage.
- Added archive JSON import preserving source timestamps, provenance, completeness declarations, chapters and duplicate-safe cache/title aliases.
- Local panel import makes no live source calls and always records completeness as unknown rather than claiming completeness.
- Added synthetic tests including eight valid chapters, archive/panel cache reuse, title aliases and structural rejection cases.
- Marked browser automation as separate manual documentation; no live capture is claimed.
