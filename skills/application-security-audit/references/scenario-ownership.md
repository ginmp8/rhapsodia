# Scenario ownership and source basis

## At a Glance

- **Purpose:** Define the nine scenario owners, their boundaries, source provenance, and evidence needed by the application security audit router.
- **Load when:** Scoping a multi-surface or full web application review, assigning a domain, or checking whether a finding belongs in an adjacent specialist.
- **Decision impact:** Fixes one owner per scenario, prevents duplicated authority and false N/A coverage, and distinguishes verified guidance from conceptual inspiration.

## Contents

- Scenario and owner map
- Cross-cutting ownership rules
- Provenance and limits
- Verified primary references

## Scenario and owner map

| ID | Scenario | Owner | Boundary |
|---|---|---|---|
| SEC-01 | Secrets, environment values, Git/history, logs, and exposed artifacts | `secure-code-review` | Existing secret and credential authority. Never validate a discovered credential or reproduce its value. |
| SEC-02 | Login, identity lifecycle, recovery, sessions, and cookies | `authentication-session-security` | Password hashing and storage are SEC-09; API rate/resource controls are SEC-05. |
| SEC-03 | Object/function/admin authorization and tenant isolation | `authorization-tenant-security` | Authentication establishes identity; it does not grant object or function access. |
| SEC-04 | Forms, server validation, output encoding, and XSS sinks | `web-input-output-security` | Query parameterization is coordinated with SEC-09; CSRF defenses are reviewed where forms use ambient browser credentials. |
| SEC-05 | Endpoint limits, quotas, request sizes, concurrency, and retry/resource cost | `api-resource-security` | Authentication and authorization decisions remain with SEC-02/03. Do not create load. |
| SEC-06 | CORS, origins, security headers, and browser policy | `browser-boundary-security` | CORS controls browser response sharing; it is not server authorization or a CSRF defense. |
| SEC-07 | Exposed files, debug/configuration, runtime and service access | `deployment-exposure-security` | Secret values and their exposure lifecycle remain SEC-01. Do not probe live paths. |
| SEC-08 | Manifests, lockfiles, dependency provenance, and advisory applicability | `dependency-supply-chain-security` | Do not install packages. A version match alone does not prove exploitability or remediation. |
| SEC-09 | Database least privilege, tenant boundary, query binding, password storage, encryption, and backups | `database-credential-security` | Passwords are adaptively hashed; reversible data encryption and backup protection are separate controls. No database login. |

The owner is exact for each scenario. `bug-security-hunter` is the separate independent broad cross-domain verifier, not a second owner for each row. `security-and-governance-review` remains specific to agent/skill packages and is not the ordinary application reviewer.

## Cross-cutting ownership rules

Use the narrowest domain skill for a direct single-domain request. Only multi-surface or full audits use the router. For those audits, every applicable scenario needs a distinct actual worker session, fresh bounded context, the same pinned source identity, and a receipt. Unknown scenarios remain open. N/A needs a concise reason and an evidence reference with a content hash.

Workers inspect only authorized source and supplied evidence. They may inspect existing tests and use safe, local, synthetic checks when scope permits. They do not send requests to live targets, use credentials, exploit or bypass controls, evade defenses, stress services, mutate targets, or remediate. The coordinator alone deduplicates and synthesizes. The independent reviewer challenges evidence and cross-domain interactions after workers finish.

## Provenance and limits

The request supplied the public conceptual inspiration [“Seguridad web con Claude: que no te hackeen la app”](https://www.youtube.com/watch?v=PHAIDd7wkkE), with 23 Portuguese auto-caption cues and captions JSON SHA-256 `1426d3940eda277e381fb971783726caeba688cf4b82ded4d535392de6dda9cd`. The video informed only the broad scenario categories. No transcript wording or creator prompt is reproduced or reconstructed. It is not a normative security source.

OWASP guidance below was checked on 2026-12-30. The [ASVS project site](https://asvs.owasp.org/) identifies version 5.0.0 as the stable release published 2025-05-30. The Cheat Sheets are guidance, not a claim that any particular application conforms. Map a review to a specific ASVS requirement only after reading that requirement and recording applicable evidence.

HR-0011.01 and HR-0012.01 are independently developing standards/evaluation drafts. This package does not claim Codex invoked, evaluated, or conforms to either draft. The candidate can be refined when those independent results are available.

## Verified primary references

| Area | OWASP reference |
|---|---|
| Authentication and recovery | [Authentication](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html); [Forgot Password](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html) |
| Sessions | [Session Management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) |
| Authorization | [Authorization](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html) |
| Forms and output | [Input Validation](https://cheatsheetseries.owasp.org/cheatsheets/Input_Validation_Cheat_Sheet.html); [Cross Site Scripting Prevention](https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html); [CSRF Prevention](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html) |
| API controls | [REST Security](https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html); [REST Assessment](https://cheatsheetseries.owasp.org/cheatsheets/REST_Assessment_Cheat_Sheet) |
| Browser boundary | [CORS Security](https://cheatsheetseries.owasp.org/cheatsheets/CORS_Security_Cheat_Sheet.html); [HTTP Headers](https://cheatsheetseries.owasp.org/cheatsheets/HTTP_Headers_Cheat_Sheet.html) |
| Dependencies and provenance | [Vulnerable Dependency Management](https://cheatsheetseries.owasp.org/cheatsheets/Vulnerable_Dependency_Management_Cheat_Sheet.html); [Software Supply Chain Security](https://cheatsheetseries.owasp.org/cheatsheets/Software_Supply_Chain_Security_Cheat_Sheet.html) |
| Database and passwords | [Database Security](https://cheatsheetseries.owasp.org/cheatsheets/Database_Security_Cheat_Sheet.html); [Password Storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html); [Cryptographic Storage](https://cheatsheetseries.owasp.org/cheatsheets/Cryptographic_Storage_Cheat_Sheet.html); [SQL Injection Prevention](https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html) |
