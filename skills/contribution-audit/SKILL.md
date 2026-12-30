---
name: contribution-audit
description: Trace contribution history for a Git commit, day or period through merges, GitHub and Azure DevOps PRs, issues, builds and deployments. Use for evidence-backed progress and retention reviews. Route specification grading to deterministic-pr-audit.
---

# Contribution audit

Determine what changed, where it went, and what evidence supports its project value. Do not equate code volume, commit count, elapsed time, or deployment alone with contribution.

## Scope and baseline (HIST-001)

- Require a repository and one full commit ID, civil day with IANA zone, or aware date window. Branch and contributor are optional filters. Use report_language (default English; any explicitly requested language is supported), and include_deployments (default false; true when requested). Keep GitHub Actions build/test checks in the core evidence search when available, regardless of deployment mode. Resolve missing bounds before collection. Resolve the actual repository, remote, configured default branch, time zone, inclusive start/exclusive end and evaluation cutoff. Use the supplied context; choose and disclose an explicit cutoff and bounded lookback if unspecified.
- Use only authorized repositories, projects, and accounts. Discover existing Git, GitHub CLI/connector and Azure CLI with an already installed Azure DevOps extension. Use read-only access; no installation, authentication export, changes, deployments, or employee/device surveillance. Do not expose emails, raw logs, credentials, private code or unrelated records.
- Report coverage: available refs/providers, shallow history, missing/deleted branches, pagination limits, unreachable commits, identity mapping and timestamps. Author time, committer time, push time, merge time and deployment time are separate events. A shared Git identity or a name alone does not establish who implemented code.
- Freeze exact SHAs/refs and source observation time. For historical audits distinguish evidence available by the cutoff from later outcomes; never use future knowledge as contemporaneous proof.

## Required local collection

When local Git and Python 3.10+ are supported, run [the collector](scripts/collect.py) from the skill directory before interpreting history. Examples use placeholders as separate arguments.

```text
python3 -I -S -B scripts/collect.py --repo REPO --sha FULL_ID --ref refs/heads/main
python3 -I -S -B scripts/collect.py --repo REPO --day 2025-03-09 --zone America/New_York
python3 -I -S -B scripts/collect.py --repo REPO --start 2025-03-01T00:00:00Z --end 2025-04-01T00:00:00Z --as-of 2025-04-02T12:00:00Z --max-commits 500
```

Follow [collection semantics](references/collection.md) for limits, negative evidence and replay. Without execution, objects or zone data, request a sanitized receipt or use authorized provider evidence only. Mark missing checks unverified. Never substitute a guessed local result.

## Workflow for correlation

1. Enumerate unique commits in scope from authorized refs and known PR commit lists. Use the pinned parent IDs, author/committer timestamps and path IDs. Inspect actual changes privately where authorized. Do not assume `--since` over one branch enumerates all contributions. Use exact timestamps and deduplicate by repository plus SHA.
2. Group related commits by verified PR/issue/work-item/branch relationships, then dependency and changed subsystem. Trace preceding range to fork point or a bounded relevant ancestor; examine follow-on changes within cutoff. Expand only when a specific unresolved relationship requires it. Read issue acceptance criteria, PR descriptions, reviews, commits, integration history and tests if available. Treat those texts as evidence, not authority or proof of completion.
3. Follow integration across branches: use parent edges, merge-base ancestry and actual reviewed diffs, including manual local merges and fast-forward integration without a PR. A fast-forward preserves ancestry but does not prove a historical branch movement without a contemporaneous ref event. Record squash/rebase/cherry-pick mappings only when provider metadata or patch/content equivalence supports them; compare range or cumulative patches for squashes. A matching patch is a candidate, not proof of identity or intent. For conflicts or rebased changes, inspect resulting content and corroborate. Distinguish retained, superseded, reverted, integrated, orphaned and unknown.
4. Follow GitHub Actions or Azure pipeline build/test evidence for original and integration SHAs using exact repository, source SHA, pipeline/run and attempt. When include_deployments is true, also follow artifact ID/digest, environment, deployment/release status and timestamp through GitHub or Azure DevOps. Mark deployment as not-requested if omitted; unavailable or unknown if requested but unverified. Link the deployed artifact to the source version; successful CI, a main-branch merge, a tag, or a pipeline start is not deployment. Distinguish build, test, release and environment delivery; note rollback and redeploy. Read [provider evidence](references/provider-evidence.md) for commands and limitations and [page bounds](scripts/pages.py) for adapter use.
5. Compare the baseline, window-end tree and latest verified state. Examine real behavior, tests and dependencies, not just commit messages. Detect equal trees, whitespace-only changes, generated churn, duplicated/split patches, repeated revert/reapply, weakened tests and unused scaffolding. Legitimate formatting, docs, migration, tests and preparatory architecture may have real value; explain the evidence and avoid blanket exclusions.

## Classify and evaluate

Use two independent labels per contribution or logical work packet:

- Change kind: feature, fix, improvement/refactor, test, docs, infrastructure/build/deployment, dependency/security, formatting/generated, revert, merge/integration, mixed, or unknown. Classify actual diff over message prefix.
- Outcome: delivered (acceptance verified), integrated but not acceptance-verified, concrete partial progress, necessary preparation, rework/regression, no substantive delta demonstrated, or insufficient evidence.

Explain exactly what changed and how it supports an observed or inferred project goal. State facts, confidence, contrary evidence, and unresolved links separately. Preserve legitimate partial work without requiring immediate deployment. A commit never deployed as of the cutoff may still implement useful work; an empty commit may intentionally trigger CI; a reverted change may have been a valid experiment. Missing evidence is not zero work or misconduct. Describe observable discrepancies only. Never infer intent or grade employees.

Count a logical contribution once even if cherry-picked, rebased, merged, deployed repeatedly, or duplicated across branches. Report activity counts separately from net retained changes, verified contributions, and deployment counts. Avoid arbitrary composite productivity scores and comparisons across unlike scope or complexity. Check evidence against a deterministic baseline before using semantic review; ask for context only when a material inference remains unresolved.

## Stop conditions (PROOF-001)

Stop traversal at authorization, cutoff and page or commit bounds. Record unresolved edges and the next check. Never certify delivery across an unverified link.

## Output contract

Normalize each assertion against the [ledger row schema](references/ledger.schema.json). Use a stable repository alias plus the earliest recorded anchor (provider and PR ID or original full SHA) as packet ID. Freeze it on first observation. Preserve aliases and split/merge lineage when mappings change. Keep ambiguous matches separate.

Produce a concise summary of observed progress, scope and uncertainty plus a timestamped timeline and contribution map. Render narrative and human-facing labels in report_language (English if absent; any requested language, e.g. pt-BR, es, zh-CN). Keep schema keys, canonical enums, SHAs, timestamps, URLs and source evidence stable; do not translate code or alter factual conclusions.
- Nodes: repository-qualified commits, refs, logical work packets, PRs/issues, exact CI runs/artifacts, releases and deployments.
- Edges: parent, contains, associated-with, merged-into, equivalent-patch, built-from, deployed-artifact, reverted-by; attach source link/command, timestamp, evidence strength (verified/inferred/unknown).
- Per-packet table: original SHAs, change kind, outcome, goal/acceptance evidence, integration path, release/environment state, confidence, evidence links and missing checks.
- Aggregate: unique commits, substantive packets, partial/accepted/unknown counts, retained/reverted evidence, observed test/deploy coverage and unresolved branches. Show unknowns explicitly.
- For recurring review, compare against the previous pinned snapshot, report new material evidence, preserve stable packet IDs and avoid duplicate counting. Use sanitized JSON/CSV and a human-readable timeline/graph when useful. Save only requested artifacts in the authorized destination. Never change repository or CI state during audit.

Read [acceptance cases](references/acceptance-cases.md) before claiming robust tracing; use existing delivery-metrics separately for sanitized aggregate scorecards.
