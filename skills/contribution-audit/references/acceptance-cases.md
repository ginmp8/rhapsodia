# Acceptance cases

These are synthetic expectations, not observed production results. Use for bounded review or a temporary Git fixture; never modify a real project during audit.

| Case | Expected result |
|---|---|
| A implements a tested parser as the first part of a January feature; no deploy yet | Concrete partial progress; no deploy evidence is not failure |
| A is merged via B into main, a successful run builds main SHA, deployment record names the matching artifact | Verified ancestor/integration, build and deployment edges distinguished; count A once |
| Source commits are squashed into a different SHA | Map with PR record + cumulative diff; do not require original SHA ancestry |
| Patch is cherry-picked twice (same content) and later reverted on one branch | Candidate patch equivalence corroborated; one logical contribution; per-target retention distinct |
| CI succeeds on a synthetic PR merge commit but deployment is unknown | Build/test evidence only, no inferred production delivery |
| Empty commit triggers a pipeline by design | Empty code delta; operational value if trigger and result evidenced |
| Whitespace-only commit or generated file volume with no evidence of functional change | No substantive delta demonstrated, not proven intent to inflate |
| Small one-line fix with a regression test | Feature/fix progress or acceptance according to exact evidence; not low productivity |
| PR is closed unmerged, branch removed, remote unauthorized | Coverage gap or closed-unmerged; no claim work never existed |
| Commit author name shared by multiple agents | Attribution unknown unless corroborated |
| Later release after historical cutoff | Separate subsequent outcome, not evidence known on audit date |
| Code appears unused but supports later dependent PR | Preparation or partial progress when linked; otherwise uncertain |
| Two builds for same SHA, one rollback | Distinct deployment events; net contribution counted once, current environment state separate |

| Fast-forward without PR | Same SHA ancestral to target; no fabricated merge commit or historical ref movement |
| Rebase onto a divergent base | Changed SHA, candidate patch equivalence corroborated by content/metadata; no double count |
| Deployment not requested | CI still traced; deployment explicitly not requested, not a negative finding |
| Report requested in Spanish or Chinese | Localized narrative; stable schema keys, categories, object IDs and evidence |
