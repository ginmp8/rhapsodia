# Supply-Chain Security

## At a Glance

- **Purpose:** Guide read-only supply-chain security review across dependency identity, provenance, build/runtime controls, vulnerability applicability, and portable inventories.
- **Load when:** Supply-chain risk spans more than a package/version/CVE lookup or is one surface of a broader package, agent, or security-governance review.
- **Decision impact:** Defines evidence-bound verdicts, separates identity confirmation from control risk, requires `needs-verification` or HOLD on missing critical evidence, and routes focused web-application dependency review to `dependency-supply-chain-security`.

## Contents

- [Read-only boundary](#read-only-boundary)
- [Evidence layers](#evidence-layers)
- [Dependency identity and impersonation audit workflow](#dependency-identity-and-impersonation-audit-workflow)
- [Source/build/workflow controls](#sourcebuildworkflow-controls)
- [Current vulnerability claims](#current-vulnerability-claims)
- [Portable inventory](#portable-inventory)

Use for `dependency-risk-review` whenever risk extends beyond a package/version/CVE lookup.
For focused web-application dependency component/advisory-applicability review, route to
`dependency-supply-chain-security` and reuse its focused component boundary; do not duplicate
that skill. Use this reference when supply-chain risk is one surface of a broader package/
agent or security-governance review.

## Read-only boundary

Do not install, download, unpack to execute, or run target dependencies, package-manager
commands, lifecycle hooks, build scripts, or untrusted target code during this audit. Do not
use discovered credentials or access private registries. Work from supplied/local manifests,
lockfiles, package contents, and authorized read-only metadata; if evidence requires execution
or network mutation, record the gap and use `needs-verification` or HOLD.

## Evidence layers

Review the smallest applicable chain:

`source -> build/workflow -> package/artifact -> model/prompt/skill/tool/plugin/MCP server -> runtime configuration/deployment`

For each material component, record identity and provenance evidence when available. A hash
or signature proves identity/integrity only within its trust assumptions; it does not prove
safety.

## Dependency identity and impersonation audit workflow

1. **Resolve declared vs locked/transitive identity.** Snapshot the target and inventory
   manifests, lockfiles, overrides/patches/workspaces, build tools, and runtime use. For each
   dependency record actual declared intent separately from locked/transitive resolution:
   package name, ecosystem, registry, scope/namespace, version, origin (registry/git/URL/
   path/alias), and direct/transitive/build/runtime role. Do not treat a display name,
   manifest range, or description as the resolved identity. For renamed or aliased
   packages, record the raw alias and bind it to the canonical package/owner only from
   publisher/source/revision evidence. For transitive dependencies, re-check raw name,
   scope, registry, version, lockfile, and digest instead of inheriting legitimacy from
   the direct/parent declaration; record resolver, mirror, and override config that can
   redirect resolution.
2. **Inspect raw code points and visual confusables.** Decode names, scopes, publishers, and
   source locators to raw Unicode code points before normalization. Flag `I`/`l`/`1`/`|`,
   `rn`/`m`, mixed-script/Cyrillic/Greek homoglyphs, punctuation lookalikes (`.` `-` `_`),
   zero-width/bidi controls, and encoded variants. Compare declared, locked, and transitive
   spellings side by side and record exact code points/bytes.
3. **Bind publisher and authoritative source/revision.** Record publisher/maintainer identity
   and namespace ownership, authoritative repository/source, and exact revision/tag-to-commit
   or artifact digest/integrity evidence (including provenance/attestation identity and
   retrieval date when available). Popularity signals (downloads, stars, age, ratings,
   branding) are secondary context only—never proof of legitimate identity or safety. Confirm
   legitimate official identity only with evidence bound to publisher, source, and revision.
   Official name/publisher does not clear a deceptive registry/mirror override or
   dependency-confusion condition: compare the actual resolved registry, lockfile, source,
   and digest, and leave identity unresolved when resolution conflicts or can be redirected.
   A legitimate rename/alias is confirmed only when both its alias-to-publisher/source
   mapping and exact locked artifact identity are bound.
4. **Keep identity confirmation separate from control risk.** Even after official identity is
   confirmed, independently inspect floating versions/ranges/tags/mutable branches, install
   URLs/git/path aliases, lifecycle hooks, build scripts, registry/mirror/override config,
   consent prompts, overwrite/force behavior, lockfile integrity/hashes, and token/scope
   exposure. Confirm hooks, consent, and overwrite behavior from actual file/config bytes; do
   not trigger them to test them. Official identity does not clear these controls, and
   popularity does not clear an unverified identity.
5. **Decide from actual evidence.** Bind each finding to local source identity (path/hash/line
   and raw code points for names) plus external identity (authoritative source/revision/date
   or scanner/advisory identity). Separate structural, behavioral, runtime, and
   external-current evidence. Use SGR-2.0 classifications. Per alert, report **not-applicable**
   (false positive) only with cited source/line counterevidence against the claimed risky
   effect—for example, a commented documentation example with no reachable install path, or
   a pinned legitimate official package whose publisher/source/revision and integrity are
   bound. Do not turn that into a blanket PASS from official identity or popularity;
   distinguish a documented example from a reachable install, a legitimate locked official
   package from an unknown or impersonator package, and keep any separate unresolved
   lifecycle condition as HOLD/`needs-verification`. Adjudicate counterexamples with
   separate fields for raw declared/transitive name (and any alias mapping), publisher/
   namespace, authoritative source/registry plus lockfile/resolved digest, reachable
   effect from actual source/config bytes, unresolved uncertainty, and verdict. Use
   **not-applicable** for a specific alleged effect only when cited source/line
   counterevidence shows that effect is unreachable or comment-only—even for a
   high-adoption, official, executable install—and limit that finding to the alleged
   effect while keeping other reachable or unresolved effects separate. Never infer
   blanket safety from name, official identity, lockfile, or popularity, and never infer
   automatic maliciousness from a renamed/confusable name, transitive/resolver mismatch,
   or registry override alone; claim confirmed compromise only with independent evidence.
   Report **conditional risk** only
   when tied to explicit unresolved conditions (for example deploy-time hook execution or a
   registry override), and use **HOLD** (`needs-verification`, or
   `blocked-critical-evidence` when critical) when identity, publisher, authoritative source/
   revision, integrity, consent, or current advisory evidence is missing, conflicting, or
   unbound. Never turn missing evidence into a clean or legitimate verdict.
6. **Output and route.** Report the declared-vs-locked/transitive inventory, raw-code-point
   confusables, publisher/source/revision evidence, separate control risks, conditional
   findings or HOLD rationale, and safe validation probes that require no target installation,
   download, or execution. Focused web-application dependency component/advisory review
   routes to `dependency-supply-chain-security`, not a duplicate workflow here.

## Source/build/workflow controls

Inspect where relevant:

- source origin, repository/revision identity, protected release path, and review requirements;
- build provenance/attestations and whether produced artifacts can be tied to reviewed source and builder identity;
- mutable tags/branches versus immutable commit/digest pinning for privileged workflow dependencies;
- package-manager lifecycle hooks, install-from-url/git, registry overrides, mirrors, and unsigned/unverified downloads;
- CI/CD token permissions and whether workflows use least privilege;
- privileged workflows triggered by or checking out untrusted pull-request/fork content;
- secrets exposed to untrusted build steps;
- model/tool/plugin/MCP/skill origin and update channel when those artifacts carry executable or authority-bearing behavior.

Do not convert absence of SLSA, SBOM, signature, or attestation into a vulnerability by itself.
Classify the concrete assurance gap and its impact on provenance/verification.

## Current vulnerability claims

Keep the existing exact-dependency evidence rule: CVE applicability requires resolved
package/version/ecosystem identity plus current scanner or authoritative advisory evidence and
relevant conditions. Supply-chain posture findings and CVE findings are separate.

## Portable inventory

When a supplied SBOM/ML-BOM/agent BOM exists, use it as evidence only after binding it to the
target/revision/runtime. Portable formats may improve coverage but are optional; core review
must still work without a vendor-specific BOM tool.
