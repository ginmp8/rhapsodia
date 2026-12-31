---
name: web-input-output-security
description: Review server-side form and request validation, output encoding, and XSS-sensitive data flows from authorized source and safe local evidence. Use for web input/output handling; database query binding belongs to database-credential-security and broad audits to application-security-audit.
---

# Web Input and Output Security

## Scope and route

Trace untrusted values from forms, URLs, APIs, stored content, and integrations to validation, business logic, templates, browser sinks, and responses. Own server-side input validation, safe output encoding, sanitization contracts, and XSS-sensitive sinks. Coordinate SQL/NoSQL query binding with `database-credential-security`.

## Workflow

1. Pin the source or supplied artifact. Identify inputs, validation boundaries, data transformations, templates, serializers, and output contexts.
2. Check syntax and semantic validation on the server, framework auto-escaping, context-specific encoding, unsafe rendering APIs, validation bypasses between client and server, and stored/reflected flows.
3. Inspect relevant existing tests. If authorized, use inert synthetic marker text in a local fixture and verify it remains data in its output context; do not use executable payloads or a live target.
4. Report exact source and test evidence, context, observed behavior, likely impact, and coverage gaps. Distinguish input validation from output encoding and authorization.

## Rules and boundaries

- Client-side validation is not a server control. A valid identifier does not establish access permission.
- Do not generate or run exploit strings, browser payloads, bypass attempts, or destructive tests. Do not submit data to a live service.
- Database query construction belongs to `database-credential-security`; CSRF protections for ambient browser credentials are included only when they materially intersect the form flow.
- Stop at evidence boundaries. Framework defaults or a sanitizer name alone do not prove safe contextual output.

## Output contract and stop conditions

Return pinned source identity, input-to-output paths, context-specific findings, evidence, and limits. References: [OWASP Input Validation](https://cheatsheetseries.owasp.org/cheatsheets/Input_Validation_Cheat_Sheet.html), [Cross Site Scripting Prevention](https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html), and [CSRF Prevention](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html). Guidance does not certify the application.
