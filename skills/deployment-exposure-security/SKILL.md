---
name: deployment-exposure-security
description: Review exposed files, debug surfaces, runtime configuration, service access, and deployment differences from authorized source or supplied artifacts. Use for deployment exposure; secret values belong to secure-code-review and broad audits to application-security-audit.
---

# Deployment Exposure Security

## Scope and route

Review what a web deployment may expose through tracked or packaged files, build output, debug behavior, runtime configuration, service/network access, and environment-specific settings. Own static exposure and least-service-access review. Credential values and rotation remain with the existing `secure-code-review` skill.

## Workflow

1. Pin the source and identify the supplied deployment/build surfaces: manifests, packaging rules, config templates, routes, container/service definitions, and environment differences.
2. Check debug consoles and verbose errors, directory/index exposure, backup/temp/source-map files, unintended public config, unnecessary services/listeners, and least access between application and supporting services.
3. Use repository/build configuration and provided inventories. Do not request or probe live paths, enumerate hosts, or inspect unsupplied production systems.
4. State which exact static or supplied surfaces were inspected, findings and redacted evidence, deployment facts still unknown, and safe owner-directed next steps.

## Rules and boundaries

- File existence in source does not prove public exposure. Require packaging, route, or deployment evidence before claiming reachability.
- Do not include secret material in evidence. Route secret-bearing values to `secure-code-review` without copying them into reports.
- Do not execute a deployment, publish a build, change configuration, connect to infrastructure, or test live endpoints.
- When runtime or environment evidence is absent, report exposure as unknown instead of inferring production behavior from local defaults.

## Output contract and stop conditions

Return pinned source identity, inspected packaging/runtime surfaces, evidence-backed exposure findings, and deployment gaps. Use the [OWASP ASVS](https://asvs.owasp.org/) as a verification framework and [HTTP Headers Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/HTTP_Headers_Cheat_Sheet.html) for response-policy guidance. These references do not prove deployment state.
