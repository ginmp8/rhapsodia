---
name: dependency-supply-chain-security
description: Review web application dependency manifests, lockfiles, provenance, and advisory applicability from authorized source and supplied public evidence. Use for component and supply-chain risk; do not install packages, and route secret exposure to secure-code-review.
---

# Dependency and Supply Chain Security

## Scope and route

Review direct and transitive web application dependencies, lockfile consistency, package sources, integrity/provenance evidence, build tools, and the applicability of supplied or publicly available advisories. Own component risk analysis; secret exposure remains with `secure-code-review`.

## Workflow

1. Pin the repository/artifact and inventory supported manifests, lockfiles, build tools, and supplied SBOM/provenance data.
2. Compare declared and locked components, versions, sources, integrity metadata, and relevant build/runtime use. For each advisory, record affected version range, platform/feature preconditions, reachability evidence, and source/date.
3. Treat automated alerts as candidates. Separate confirmed identity, affected-version match, reachable component, and material application impact. Note unavailable registries or advisory data.
4. Report source-pinned evidence, stale or missing inventories, findings, and unverified assumptions. Do not change manifests or suppress alerts.

## Rules and boundaries

- Never install, update, execute, or download a dependency to inspect it. Do not run package manager hooks or build scripts.
- A package name or version match alone does not establish exploitability, safety, provenance, or successful remediation. Lockfiles and hashes prove only the recorded relationship.
- Do not use discovered credentials or access private registries. If current advisory evidence is unavailable, mark it unavailable rather than guessing.
- Keep exact source identity and advisory retrieval date; advisory applicability can change independently of the skill version.

## Output contract and stop conditions

Return source identity, dependency surfaces and coverage, advisory source/date, applicability evidence, confidence, and gaps. References: [OWASP Vulnerable Dependency Management](https://cheatsheetseries.owasp.org/cheatsheets/Vulnerable_Dependency_Management_Cheat_Sheet.html) and [Software Supply Chain Security](https://cheatsheetseries.owasp.org/cheatsheets/Software_Supply_Chain_Security_Cheat_Sheet.html). No install or scan is implied.
