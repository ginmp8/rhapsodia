# Changelog

## [0.1.0] - 2026-12-31

- First tracked version of `security-and-governance-review`; no earlier release is implied.
- Clarified per-alert `not-applicable` evidence requirements for dependency alerts, including source/line counterevidence, documented examples versus reachable installs, locked official versus impersonator identity, and separate unresolved lifecycle conditions.
- Added planned evals for pinned official/commented-example claims, confusable identity/registry mismatches, dynamic unresolved targets, and source-registry mismatch fixtures.
- Expanded `dependency-risk-review` with a no-install audit workflow for declared vs locked/transitive identity, raw code points and visual confusables, publisher/authoritative source/revision binding, secondary popularity, separate control-risk evidence, and conditional-risk/HOLD decisions.
- Routed focused web-application dependency component/advisory review to `dependency-supply-chain-security` without duplicating it.
- Added planned activation scenarios and a concise synthetic dependency identity example.
- Extended planned dependency adjudication evidence with synthetic counterexamples for renamed/aliased locked packages with unverified lifecycle effects, official packages with deceptive registry overrides/dependency confusion, high-adoption executable installs with comment-only alleged effects, and transitive confusable/resolver mismatches.
- Added reference guidance and matching synthetic prompts to separate raw name, publisher, source/registry/lock/digest, reachable effect, uncertainty, and verdict without blanket safe or automatic malicious verdicts from name or popularity.
