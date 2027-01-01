# Official transcript panel fallback

Local panel import is a fallback only when the owner can already see and access the official visible Transcript panel. Save the panel HTML locally, then run (direct entrypoint shown):

```sh
python3 skills/video-transcript/scripts/video_transcript.py import panel.html --video VIDEO_ID
```

The importer is silent and offline: it makes no live source calls, starts no background requests, and performs no browser automation or live capture. If the panel is unavailable, hidden behind sign-in, paywall, geo/captcha or any access restriction, stop immediately. Do not request credentials, reuse cookies, change proxies, or try alternate endpoints or access paths, and do not retry after a restriction. The separate live `fetch` client applies the same stop boundary: automatic redirects are disabled, cookies are never persisted, resent, or accepted from caller inputs, and redirects, consent markers (including normalized/escaped forms), and HTTP 401/403/407/429/451 stop immediately before any cookie synthesis, retry, or alternate access.

## Structural contract

The parser accepts one unique visible Transcript panel, one Transcript heading, one form with one textbox, and one bounded cue body. When a nested header is present it must contain exactly one immediate form with exactly one textbox; standalone or ARIA-only orphan textboxes and password fields are rejected. Hidden panels, hidden ancestors (including closed `<details>` elements), and hidden cue text (including CSS declarations such as `display:none ! important`) are rejected. Missing headers/forms/headings, duplicate headings, orphan or unnamed buttons, unrelated Recommendations siblings/content, and orphan text under headings/controls or outside the cue body are rejected. Cue HTML entities (including escaped quotes) are decoded without dropping quote characters. Duplicate or non-increasing timestamps, malformed timestamps/text fields, and truncated HTML/cues are rejected.

Panel imports preserve timestamps and local provenance (SHA-256 and byte count) but always record completeness as `unknown`/`false`; a list of chapters or visible cues is never treated as proof of completeness. Declared panel video/language/title/timestamp metadata must agree with CLI overrides. Archive metadata lookup accepts `<video-id>/video.json` or language-side `video.json`, rejects conflicts/symlinks, and keeps safe non-copying title aliases. Different content for an existing cache key is rejected.

Native browser automation, if used at all, is separate manual documentation outside this skill and is not claimed by the CLI. Do not describe saved-panel import as live capture.
