---
name: contribution-audit
description: Trace contribution history for a Git commit, day or period through merges, GitHub and Azure DevOps PRs, issues, builds and deployments. Use for evidence-backed progress and retention reviews. Route specification grading to deterministic-pr-audit.
---

# Contribution audit

Determine what changed, where it went, and what evidence supports its project value. Do not equate code volume, commit count, elapsed time, or deployment alone with contribution.

## Choose execution before review

**Direct is the default.** For ordinary audits and narrow questions, spawn zero workers. Resolve scope, collect and correlate below, run only needed checks inline and report as the direct parent. A CLI receipt establishes a domain result only. Never invent worker identity, trace or verification. Direct use needs no plan, sidecar or installed specialists for the core audit.

**Select by question.** After collection, use the following axes in either mode. For each applicable typed check, follow the named package's SKILL.md and bundle contract. From its directory run `python3 -I -S -B scripts/validate_evidence.py --input bundle.json` on sanitized evidence. In direct mode omit worker requirements. Interpret exit 0 by the actual receipt, preserve exit 2 uncertainty/conflict/invalidity and mark unavailable validation N/D. Continue supported direct evidence checks.

- `contribution-audit-integration` resolves historical Git/PR membership. Pin source time, parents, baseline, base and provider events. Count eligible code separately from integration through the inclusive UTC cutoff. Complete later events are excluded-by-cutoff. Incomplete coverage stays unknown even with current ancestry or a synthetic merge.
- `contribution-audit-delivery` checks one exact build attempt and, only on request, its artifact and one environment through cutoff. Keep build-only input separate. Neither a ready receipt nor linked metadata alone establishes artifact byte integrity or acceptance.
- For a material unresolved claim, use `implementation-reachability-auditor` for a live path or `verification-oracle-auditor` for what a test proves. Limit each to the disputed behavior. The parent retains collection, provider bounds, ledger reconciliation, judgment and reporting.

**Compose only on explicit orchestration request or mandate.** Follow the [parent sidecar binding](references/orchestration-sidecar.md) before dispatch and through acceptance. Never silently switch modes.

1. Before dispatch freeze the authorized `dynamic-workflow-plan/v1` and independently retain its digest. List every candidate axis, applicability and reason, required or optional status, permitted fallback, distinct required executor assignments and write ownership. Pin repository/scope, cutoff, exact source revision, skill versions, bounded input digests and supported host set with adapter and capability per mode. Missing capability cannot change applicability. Compare actual plan content and inputs against trusted pins before any start, again on retries and at acceptance. Reject mismatch or unverifiable pins before dispatch. Replan changes as a new run.
2. Only the parent maps native capabilities. Direct needs read/CLI access for local checks. Composed needs native isolated dispatch and observable executor, input, output and trace for each attempt. Keep adapter syntax out of specialist instructions. Default to read-only workers and one parent writer for requested artifacts. Otherwise verify resolved authorized paths are pairwise disjoint before launch and enforce ownership on every write. Block overlap, ambiguous ownership or escapes.
3. Send each applicable required axis by bounded `handoff/v2` to its own actual distinct native executor with separate context and trace. Check returned evidence against the original assignment. Same-model sessions can satisfy execution separation when observed. Record producer and reviewer model identities and label same-model review epistemically non-independent. Never infer independent judgment from separate sessions.
4. Validate one shared `orchestration-evidence/v1` sidecar per host with the installed `adaptive-workflow-orchestration` validator. Require structural eligibility and independent execution and source checks before domain pass. Compare native observations with the frozen plan, host, adapter capability, worker, axis, scope, exact source/version, actual input digest and fresh attempt. Verify observed output and trace digests against that same attempt. Reject replay across hosts, workers or attempts, missing bindings, cached substitutes and self-asserted success. Structural validation cannot authenticate execution. Preserve legacy plans and handoffs in their original scope only. Never synthesize evidence or define a replacement format.
5. Reconcile every pinned axis individually. Credit only completed, validated, in-scope work with matching evidence. Name missing adapters, reused required executors, absent traces, unknowns, failures and incomplete coverage. Any unmet required axis means partial or blocked, never full pass. Inline, mock or fallback work earns zero required credit. Only for an unavailable optional worker with explicit prior request or authorization, record permission and cause, run the allowed substitute and label both axis and aggregate degraded. Reject unauthorized substitution as a failed run. Show skipped optional work.
6. Keep one logical review item per skill + scope + input digest across retries, with separate attempt traces. A changed key creates another review item. Neither report text nor status defines identity. Only collector and ledger determine contribution counts. Keep distinct integration events, alias conflicts (unknown pending corroboration) and attempts separate from contributions.
7. For support claims run actual direct and orchestrated checks separately on the pinned primary host and on a second host when available. Require a distinct observed native receipt per host and mode. Report missing or unsupported cells N/D. Direct observation proves no worker execution. Use the [semantic evaluation cases](evals/parent-semantics.md) for acceptance.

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
