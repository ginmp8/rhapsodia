---
name: api-resource-security
description: Review API request limits, quotas, pagination, concurrency, retries, and resource-cost controls using authorized source and bounded offline evidence. Use for abuse resistance and resource exhaustion controls; authentication and authorization belong to their specialists, and broad audits to application-security-audit.
---

# API Resource Security

## Scope and route

Review controls that bound request size, frequency, work, concurrency, pagination, expensive operations, and retry amplification in web APIs. Authentication and session lifecycle belong to `authentication-session-security`; access decisions belong to `authorization-tenant-security`.

## Workflow

1. Pin the reviewed source and enumerate API operations, expensive paths, accepted sizes, quotas, queue/concurrency limits, pagination, and retry behavior from code/config/tests.
2. Check whether limits are enforced server-side at the right scope, whether error and retry behavior is bounded, whether unauthenticated and authenticated callers share meaningful protections, and whether limits can be bypassed through alternate paths.
3. Prefer static configuration/source review and existing tests. If expressly authorized, use bounded local synthetic requests or unit tests against an isolated mock; do not create load or send requests to live systems.
4. Report exact limit, scope/key, source evidence, gaps, and concrete availability or cost consequence. Separate expected behavior from measured behavior.

## Rules and boundaries

- Never run load, stress, fuzz, retry storms, credential guessing, or denial-of-service tests. Do not exceed an existing local test's declared budget.
- A per-IP control, API key, gateway policy, or client-side throttle alone does not prove an endpoint's resource budget. Verify the application boundary and all relevant paths.
- Do not invent safe limit values without workload context. Mark absent workload or platform evidence as a gap.
- Do not assess authentication/authorization semantics here; route them to SEC-02/SEC-03 owners.

## Output contract and stop conditions

Return source identity, endpoint and resource coverage, observed control values, evidence, findings, and unmeasured limits. References: [OWASP REST Security](https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html) and [REST Assessment](https://cheatsheetseries.owasp.org/cheatsheets/REST_Assessment_Cheat_Sheet). Structural review is not a capacity test or availability guarantee.
