---
name: authorization-tenant-security
description: Review web object, function, administrator, and tenant authorization from authorized source, tests, or safe local fixtures. Use for access-control and cross-tenant isolation questions; authentication/session handling belongs to authentication-session-security and broad audits to application-security-audit.
---

# Authorization and Tenant Security

## Scope and route

Review server-side decisions that permit or deny access to objects, functions, administrative routes, and tenant-owned data. Own authorization policy, per-request enforcement, role/permission changes, and tenant boundaries. Authentication and session lifecycle remain with `authentication-session-security`.

## Workflow

1. Pin the source and identify actors, roles, resources, tenant keys, routes, and state-changing operations from available evidence.
2. Trace each protected read/write/action to the server-side authorization decision. Check default-deny behavior, enforcement on every request, administrative functions, indirect identifiers, background paths, and tenant scoping in queries.
3. Compare the intended role/resource matrix with existing tests and safe synthetic fixtures. Use two synthetic tenants for local negative controls only when authorized; never probe live object identifiers.
4. Record exact source/test evidence, expected versus observed enforcement, affected data/action, and uninspected paths. Keep inferred reachability labeled as inferred.

## Rules and boundaries

- Authentication proves an identity; it does not authorize arbitrary objects, routes, or admin functions. Obscure identifiers are not an access control.
- Do not use real accounts, enumerate IDs, attempt privilege escalation, alter records, or test a live target. No bypass attempts or exploit payloads.
- Request rate/size controls belong to `api-resource-security`; SQL parameterization and database-role details are coordinated with `database-credential-security`.
- If the policy, tenant model, or target authority is unknown, report the ambiguity and keep the result partial.

## Output contract and stop conditions

Return source identity, actor/resource coverage, route or query evidence, findings with safe negative-control evidence, and gaps. Reference: [OWASP Authorization Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html) and the [OWASP ASVS](https://asvs.owasp.org/). Neither a passing unit test nor structural review alone proves tenant isolation in production.
