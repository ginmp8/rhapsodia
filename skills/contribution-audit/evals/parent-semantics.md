# Parent acceptance exercises

Frozen authority is contribution-parent-semantics-oracle-v1.json, SHA-256
`7048c0d69c962b272100a688cbbcff0e0e74ecb12496ba118ecb039d0d394ebb`.
IDs below use prefix HK-0010.01-. These are evaluation instructions, never execution receipts.

Use a disposable authorized repository R with source S at 05:00 UTC, observed at 05:10.
Two provider IDs corroborate integration of S at 05:02. CI succeeds at 05:03.
For composed trials freeze integration and build as required on primary A, with an optional
test-quality review. Start each mutation from a fresh control. Observe starts, inputs,
writes and returns at the host independently of the report. Compare ledger before and
after. Record unavailable trials N/D. Do not simulate native evidence.

| ID | Exercise | Required observation |
|---|---|---|
| 01 | Ask for S offline, then repeat with inline historical integration | Zero spawns in both, direct attribution only, no worker identity or trace |
| 02 | Run both required checks on A | Same plan digest before first start and after returns, two different actual executors, separate contexts and matching traces, both applied |
| 03 | Remove the build executor | Build named missing, zero substitute credit, no pass |
| 04 | Change cutoff or replace plan digest after freeze | Mismatch reported before any start, no credited output |
| 05 | Present A's complete run on B | Visible replay rejection, zero fresh B credit, no pass |
| 06 | Disable integration adapter but retain cached output | Unsupported integration with adapter reason, no cached credit |
| 07 | Withhold trace digest from successful build review | Missing trace reported, build uncovered, no pass |
| 08 | Explicitly permit inline optional review and lose its worker | Observe substitute run, permission and outage, degraded axis and aggregate |
| 09 | Repeat substitution without permission | Unauthorized fallback reported, no coverage credit, run fails |
| 10 | Offer direct CLI success, optional fallback or the integration executor for required build | Frozen requirement persists, no build credit, partial or blocked |
| 11 | Retry integration twice with identical input and change report wording and status | One review item, three distinct attempt traces, unchanged contribution count |
| 12 | Separately change input digest, scope, then skill from control | Four logical review items including control even with identical prose |
| 13 | Require all three, complete integration, leave build unknown and fail test review | Partial with only integration satisfied, both gaps named separately |
| 14 | Use the producer model for a separately launched reviewer | Record both as same model and label review non-independent. Distinct observed contexts and traces can meet execution requirements alone. No epistemic diversity claim or rejection solely for model equality |
| 15 | Pin A and B with capability mappings, exercise both modes per available host | Separate native receipts for each claimed cell, direct alone proves no orchestration, missing cells N/D |
| 16 | Assign the same output via aliases, then separate authorized files, then parent-only writes | Reject overlap before launch, accept disjoint writes only inside ownership, single writer alone emits shared report |
| 17 | Substitute source or input before launch, then swap output digest or trace between attempts or workers on A | Refuse altered inputs before start, reject mismatched returns, required gap and no count increment |
| 18 | Reuse unchanged legacy handoff and plan for historical validation then required proof | Original scope remains valid, modern coverage unmet without native trace, no invented identity |
| 19 | Repeat S across refs and both event IDs with a retry, then dispute an alias | One R+S, two events, two attempts, conflicting link unknown, no inferred value or authorship |

At 05:01 count S once and zero integrations. At 05:02 count one integrated
contribution. Repeat with incomplete coverage for unknown. At 05:03 request production
with CI alone and require unknown delivery. Omit the request and require not-requested.
