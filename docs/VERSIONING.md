# Versioning

RhapsodIA distinguishes **package release version** from **internal semantic contract version**.

- Package/marketplace/plugin metadata for this source candidate is `0.20.0`.
- The catalog contains 92 skills and eight native profiles. Skill releases follow their own `VERSION` and `CHANGELOG.md` where tracked. Local Graph Engine advances from `3.2.0` to `3.3.0` for additive Python syntax evidence. Runtime Harness advances from `1.3.1` to `1.3.2` for root validation. Other skill and schema versions remain unchanged.
- Internal contracts use independent semantic identities such as `agent-system-contract/v4`, `dynamic-workflow-plan/v1`, `convergence-plan/v1`, `workflow-plan/v1`, and `workflow-plan/v2`.
- Do not global-search/replace internal contract versions merely to match the package release.
- Release validation must fail when known package metadata diverges from `marketplace/catalog.json`.
