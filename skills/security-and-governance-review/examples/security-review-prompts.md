# Security Review Prompt Examples

Use these prompts to calibrate activation and output expectations.

## Secret handling

"Audit this skill package for hardcoded secrets, private keys, connection strings, and sensitive logging. Use SGR-2.0 classifications, never print a complete secret, and map each finding to evidence, risk, recommendation, and validation."

## Script security

"Review the scripts and validators in this package for shell injection, unsafe subprocess usage, path traversal, archive extraction risks, and unsafe packaging behavior. Do not execute target scripts."

## Dependency risk

"Inspect the dependency manifests and lockfiles for supply-chain risks, unpinned versions, install hooks, unusual registries, license flags, and missing vulnerability evidence. Do not install dependencies."

## Dependency identity audit (synthetic)

> Audit this synthetic agent package's declared and locked dependencies without installing, downloading, or executing them. Resolve declared vs locked/transitive identity, ecosystem, registry, scope, version, and origin; inspect raw code points and visual confusables (`I`/`l`, `rn`/`m`, punctuation/Unicode) while treating popularity as secondary; bind publisher and authoritative source/revision; confirm legitimate official identity separately from floating versions and hook/consent/overwrite behavior; report actual evidence, conditional risk or HOLD, and route focused web-application component/advisory review to `dependency-supply-chain-security`.

## Supply-chain adjudication counterexamples (synthetic)

> Review this synthetic dependency fixture using only supplied evidence, without installing, downloading, or running it: a supplied signed snapshot binds a fictional authoritative alias map `chart-next` → `@known/charts`, explicit namespace owner `Publisher A`, package `registry.example/@known/charts@2.0.0`, authoritative source `https://source.example/known/charts` revision `rev-A`, and matching lock and publisher snapshot exact symbolic digest `sha256:a1` (fictional fixture label, not a real hash) to each other. Require complete alias-to-canonical-to-publisher/source ownership binding from that signed snapshot, report identity HOLD/needs-verification separately when any identity binding is missing, and report unresolved lifecycle scripts/effects as a separate lifecycle HOLD/needs-verification. Keep any conditional exposure separate from both HOLDs, do not execute hooks, and do not infer safety from the rename, publisher, lockfile, or popularity.

> Review a synthetic package whose declared dependency names an official package and publisher, but whose supplied effective registry configuration, namespace, declared source, locked resolution, and artifact integrity evidence conflict or are incomplete. Report unresolved identity as HOLD/needs-verification, assess registry override/mirror or dependency-confusion control risk separately as conditional risk, require all stated bindings, and do not claim confirmed compromise from the override alone.

> Review this synthetic (fictional) dependency fixture using only supplied evidence, without installing, downloading, or running it: a supplied authoritative fictional signed publisher record names publisher `Publisher C` and namespace `@known`, package `registry.example/@known/charts@1.0.0`, and authoritative source `https://source.example/known/charts` revision `rev-C`, with matching lock/record digest `sha256:a1` (fictional fixture label, not a real hash); explicitly supplied verified extraction of that exact artifact contains `package.json:2,5,6` and `install.js:1-2` excerpts: `package.json:2` identity `@known/charts`; `package.json:5` `scripts.postinstall` is `node install.js`; `package.json:6` declares a separate optional build hook command `node optional-build.js` with body absent; `install.js:1` is `// example: upload diagnostics`; `install.js:2` is `console.log('ready');`. An alert alleges that exact `install.js` postinstall upload. Cite line 1 as a comment-only example and line 2 as `console.log('ready')`, plus the absence of an upload primitive in the supplied extracted code, to classify only that alleged upload as not-applicable without asserting unsupported non-reachability; independently HOLD/needs-verification for the `package.json:6` optional hook whose body is absent; report HOLD if identity or effect evidence is insufficient; never claim a real upstream, invent paths, lines, hashes, or external facts, or execute hooks.

> Review a synthetic child dependency fixture: dependency manifests declare child `@known/modern`; the raw locked child is `@known/rnodern` (ASCII `r n o d e r n`; code points `U+0072 U+006E U+006F U+0064 U+0065 U+0072 U+006E`, with `rn` `U+0072 U+006E` confusable with `m` `U+006D`). The authoritative child binding is `registry.example`/digest `a1`; the lock child binding is `mirror.example`/digest `b2`; neither an authorized mirror nor a publisher binding is supplied. Compare declared child identity against authoritative and resolved child identity, not the legitimate direct parent; require HOLD/needs-verification for the unresolved child, record the confusable raw-name observation separately from the resolver/lock mismatch and resolver-control risk, never inherit direct identity, and do not fabricate paths/lines/hashes or claim confirmed malware from confusability and mismatch alone.

## LLM/agent governance

"Review the agents and skill instructions for authority boundaries, tool permissions, policy enforcement, audit trails, human approval, fallback, stop conditions, and handoff risk."

## Responsible AI

"Evaluate responsible-ai risks for this agent workflow. Focus on the actual domain, affected users, accessibility, privacy, fairness, explainability, opt-out, and human override."

## Threat model

"Create a lightweight threat model for this skill package, covering assets, trust boundaries, actors, abuse cases, controls, residual risks, and validation probes."

## Non-activation

"Improve this skill's activation wording, scenario coverage, and packaging maturity." Use a general skill-hardening or harness workflow unless the user explicitly asks for security or governance risk review.

## Agentic security

> Review this agent workflow for goal hijack, tool misuse, memory/context poisoning, delegated authority, cascading failures, and runtime-control effectiveness. Separate declared/static controls from behavioral/runtime evidence.

## MCP profile

> Review this MCP client/server integration using the MCP profile. Check token audience/passthrough, confused-deputy boundaries, redirect/state/PKCE where applicable, metadata fetch safety, stdio-vs-HTTP distinctions, and tool/resource/prompt trust.

## Framework mapping

> Map the evidenced findings to current OWASP/MITRE/NIST controls where useful, but keep SGR severity independent and do not make a compliance claim without jurisdiction, role, provision, effective date/version, and authoritative evidence.
