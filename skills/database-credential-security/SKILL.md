---
name: database-credential-security
description: Review database least privilege, tenant boundaries, query binding, password storage, encryption, and backups from authorized source or supplied evidence. Use for database and credential-storage design; login/session lifecycle belongs to authentication-session-security, and broad audits to application-security-audit.
---

# Database and Credential Security

## Scope and route

Review application database access roles, data/tenant boundaries, query construction, password storage, encryption choices, backups, replicas, and retention from source and supplied configuration. Own password hashing/storage and database credential design. Login and session lifecycle remain with `authentication-session-security`.

## Workflow

1. Pin the inspected source/config and identify database engines, data classes, application roles, tenant keys, query APIs, password lifecycle, backup paths, and supplied evidence.
2. Check least privilege by operation, tenant predicates and constraints, parameterized query construction, password hashing versus reversible encryption, secret separation, encryption/key boundaries, and backup/replica access and retention.
3. Review schemas, migrations, ORM/query call sites, redacted configuration, and existing tests. Use only synthetic local fixtures when authorized; do not connect to or authenticate with a database.
4. Report exact data path and evidence, findings, affected confidentiality/integrity boundary, and unverified runtime or operational controls.

## Rules and boundaries

- Never collect, reveal, validate, or use database passwords or connection secrets. Route an observed secret exposure to `secure-code-review`.
- Password verification normally needs adaptive one-way hashing; encryption protects recoverable data with different threat and key-management requirements. Do not conflate the two.
- Query binding is coordinated with `web-input-output-security`; object authorization and tenant access decisions remain owned by `authorization-tenant-security`.
- Do not alter data, run migrations, access production, or claim a tenant boundary from schema names alone.

## Output contract and stop conditions

Return source identity, database/data-flow coverage, redacted evidence, findings, and gaps. References: [OWASP Database Security](https://cheatsheetseries.owasp.org/cheatsheets/Database_Security_Cheat_Sheet.html), [Password Storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html), [Cryptographic Storage](https://cheatsheetseries.owasp.org/cheatsheets/Cryptographic_Storage_Cheat_Sheet.html), and [SQL Injection Prevention](https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html). No secret, database connection, or production behavior is tested by this skill.
