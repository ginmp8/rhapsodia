---
name: browser-boundary-security
description: Review CORS origins, browser security headers, and browser policy from authorized source or supplied HTTP/config evidence. Use for browser boundary settings; CORS is not authorization, and broad audits belong to application-security-audit.
---

# Browser Boundary Security

## Scope and route

Review CORS, trusted origins, credentialed cross-origin access, security response headers, and browser policy such as CSP and framing restrictions. This skill owns the browser boundary only; server authentication, authorization, and CSRF protections remain separate controls.

## Workflow

1. Pin the source or supplied response/configuration evidence. Identify browser-rendered pages, API response classes, trusted origins, credentials, caches, and deployment tiers.
2. Check exact origin matching, credential use, `Vary: Origin`, allowed methods/headers, response header policy, CSP scope, framing protections, transport policy, and dev/debug exceptions.
3. Review static config or supplied local response captures. If authorized, inspect a local mock only; do not probe a live endpoint or change its headers.
4. Report the exact policy and evidence, intended consumer behavior, risk, and missing browser/runtime evidence. Do not treat a generic header scanner as proof of application safety.

## Rules and boundaries

- CORS relaxes browser response sharing; it does not authenticate or authorize a request and does not by itself prevent CSRF.
- Do not reflect or broaden origins as a test. Do not use credentials, exploit payloads, or live target requests.
- Distinguish HTML pages from non-rendered API responses; do not demand irrelevant browser headers for every response.
- If deployment evidence is missing, mark the deployed behavior unverified even when source configuration looks restrictive.

## Output contract and stop conditions

Return source identity, response classes and origins inspected, exact header/config evidence, findings, and runtime limits. References: [OWASP CORS Security](https://cheatsheetseries.owasp.org/cheatsheets/CORS_Security_Cheat_Sheet.html) and [HTTP Headers](https://cheatsheetseries.owasp.org/cheatsheets/HTTP_Headers_Cheat_Sheet.html). Header presence alone is not a security guarantee.
