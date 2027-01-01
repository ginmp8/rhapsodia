# Changelog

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
