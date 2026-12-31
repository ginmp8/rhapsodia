---
name: skill-orchestration-design
description: Decide whether a reusable Agent Skill should stay cohesive, reuse a router, or adopt an orchestrator with independently useful specialists. Use for explicit package topology decisions and designs. Pure optimization with unchanged responsibility, topology, routes, and outputs belongs to Skill Booster. Do not use for domain execution, task runtime orchestration, or mission-owning agent design.
---

# Skill Orchestration Design

## Purpose and scope

Design the package boundary and authoring route for reusable skill compositions. The outcome is a decision and a bounded package design for an orchestrator plus autonomous specialists when that structure has independent user value. This skill is not a generic skill creator, optimizer, or runtime executor.

Use it when the user explicitly asks for a package topology decision or design, including whether to keep one skill, reuse an existing router, create a composition, or change responsibility boundaries. In read-only assessment mode, inspect and recommend only. Do not edit the package or hand work to an authoring owner until the user authorizes implementation. If the user asks only for optimization with responsibility, topology, routes, and outputs unchanged, this skill does not activate. Skill Booster owns that work. An assessment here may recommend Booster without performing the optimization.

Do not use it to perform domain work, dispatch workers for a current task, design mission-owning agent roles or their authority, or optimize an existing skill whose responsibility and topology stay the same. General package architecture smells without a requested topology decision route to `skill-package-architecture-review`. A non-skill agent profile routes to `agent-design`. Current domain execution routes to its canonical specialist or existing orchestrator. Task-specific runtime planning routes to `adaptive-workflow-orchestration`.

## Route and workflow

1. **Classify the artifact and lifecycle.** Identify the target, creation origin, user outcome, existing package, supported direct routes, relevant host capabilities, and protected evidence. Distinguish skill design from custom-agent design and task-specific runtime orchestration. Select `assess` for an explicitly requested read-only topology decision and `design` only when package design or implementation is requested.
2. **Map current behavior before proposing changes.** Record activation, names, routes, capabilities, inputs, outputs, evidence ownership, deterministic collectors, writes, and validation lifecycle. Preserve them unless the user explicitly authorizes a documented migration.
3. **Assess cohesion before topology.** Compare responsibility, activation, specialist output, authority, evidence, and validation lifecycle. File count, package size, or a request to “add workers” does not prove a useful split.
4. **Choose one decision:** keep a direct single skill; reuse an existing router; create a new composition; redesign an existing package; recommend responsibility-preserving optimization; or reject the split. Require each specialist to own a bounded output that remains useful when called directly.
5. **Choose the authoring owner.** Net-new work and architecture, semantic activation ownership, specialist-boundary, or responsibility changes go to `skill-creator-juiced`. Pure optimization that preserves responsibility, topology, routes, and outputs goes to `skill-booster`. For an adequate existing router, route requested optimization to Booster. Use Juiced only when the semantic ownership or package contract changes, and preserve the existing router and routes when possible. A targeted Booster pass after a Juiced redesign is optional only when separately justified and uses a frozen redesign baseline. Juiced retains architecture and final acceptance ownership.
6. **Specify both routes when composing.** Every specialist remains directly callable without the orchestrator, worker, adapter, or sidecar. The orchestrator owns routing, shared plan/run state, synthesis, and composed evidence; specialists own their bounded domain outputs.
7. **Reuse canonical contracts.** For new runtime-adaptive composition, use `dynamic-workflow-plan/v1`; for composed axis evidence, use `orchestration-evidence/v1`. Preserve an existing compatible plan contract. Do not create a competing schema, ranking, or validator.
8. **Define evidence before drafting.** Freeze realistic activation and semantic cases, the correct baseline, decision assertions, failure cases, and what evidence would change the design. For a net-new skill use `without-skill` when meaningful; for a changed skill pin an immutable prior version.
9. **Validate and report by evidence layer.** Run the authoring owner’s package, activation, portability, and relevant tests. Separate structural checks, executed semantic cases, native runtime traces, and unrun plans.

## Non-negotiable rules

- REQUIRED refers to an applicable axis frozen as REQUIRED in the accepted plan for a future composed run. These worker rules specify the package being designed and its acceptance tests. This design skill does not dispatch workers for an ordinary domain task.
- In a future composed run, dispatch a distinct genuine native worker for each applicable REQUIRED axis before waiting when safe. Capability or safety gates can block dispatch; a mock, inline answer, plan, or schema pass cannot substitute for a worker.
- A required direct or inline fallback never counts as composed completion. An optional fallback needs prior authorization and an explicit degraded label. Missing prerequisites yield `blocked` before execution or `partial` after incomplete work.
- Keep source and accepted-plan pins, the ordered axis-plan digest, per-host binding, native executor identity, attempt identity, and trace evidence distinct. Check actual host evidence before claiming execution.
- Keep deterministic collectors and domain ledgers authoritative. The orchestrator does not duplicate collection, invent findings, or silently change specialist ownership.
- Define specialist scope, inputs, outputs, permissions, write sets, and evaluation independently. Prevent conflicting writes through ownership, partitioning, isolation, or explicit ordering.
- Do not silently remove or rename a skill, capability, route, input, output, or direct-use path. Record an authorized migration and its validation when a break is required.

## Direct resources

- [Design workflow and ownership routes](references/design-workflow.md)
- [Composition contracts and evidence](references/composition-evidence.md)
- [Frozen activation scenarios](evals/activation-scenarios.json) and [semantic scenarios](evals/semantic-scenarios.json)
- [Supplemental HR characterization cases](evals/hr-characterization.json), kept separate from the original frozen suites

## Output contract

Return the artifact-selection decision, lifecycle and baseline, cohesion evidence, chosen topology and authoring owner, retained or migrated routes, specialist ownership and direct-call contract, composed-mode prerequisites and shared contract versions, frozen evaluation plan, validation results by evidence layer, unresolved blockers, and any behavior not executed. Label a planned scenario as planned; never claim native execution from a static plan or valid sidecar.

## Stop conditions

Stop or hand off when the requested primitive is not a skill; the target or existing routes cannot be resolved; no specialist has a distinct independently useful output; required capability, safe write isolation, or source/evaluator identity is unavailable; composition would require fabricated workers or evidence; or the only passing design silently weakens an existing contract.
