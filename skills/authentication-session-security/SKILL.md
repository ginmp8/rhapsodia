---
name: authentication-session-security
description: Review web login, identity lifecycle, recovery, session issuance, cookies, expiry, and revocation from authorized source and supplied evidence. Use when authentication or session security is the main concern; route password hashing/storage to database-credential-security and broader audits to application-security-audit.
---

# Authentication and Session Security

## Scope and route

Review how a web application establishes, changes, recovers, and ends an identity and its authenticated session. This skill owns login and recovery flows, MFA lifecycle, session creation/rotation/revocation, cookie attributes, and authentication-related responses. Password hashing and storage belong to `database-credential-security`; object/function/admin access belongs to `authorization-tenant-security`.

## Workflow

1. Pin the reviewed source or supplied artifact and list inspected authentication surfaces.
2. Trace registration/login, failure responses, MFA or federation, password reset/recovery, privilege transitions, session renewal, logout, timeout, and authentication logs where present.
3. Check server-side state transitions, token entropy and expiry, invalidation, cookie scope/flags, enumeration signals, and relevant existing tests. Separate observed evidence from expected control and unknown behavior.
4. Use only authorized source review or safe local synthetic fixtures. Do not authenticate with discovered credentials or test live accounts.
5. Report findings with location, redacted evidence, concrete impact, confidence, safe next step, and coverage gaps.

## Rules and boundaries

- Treat authentication, session management, and authorization as separate controls. A valid session does not grant access to every object or function.
- Do not use real credentials, issue password guesses, bypass MFA, or send test requests to a live target. Do not change account/session state.
- Delegate password storage algorithm and database backup/access questions to `database-credential-security`; route request quotas to `api-resource-security`.
- Stop when required source, flow, or authorization evidence is missing. Mark the surface partial or not assessed; do not infer a secure control from a framework default.

## Output contract and stop conditions

Return pinned source identity; covered flows; evidence-backed findings; uninspected surfaces; and assumptions. References: [OWASP Authentication](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html), [Session Management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html), and [Forgot Password](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html). These are guidance, not an application compliance claim.
