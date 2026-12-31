# Versioning

RhapsodIA distinguishes **package release version** from **internal semantic contract version**.

- Package/marketplace/plugin metadata for this source candidate is `0.19.1`.
- The catalog contains 92 skills and eight native profiles. Skill releases follow their own `VERSION` and `CHANGELOG.md` where tracked. Code Review moves from `0.1.2` to `0.2.0` because combined review now requires distinct observed contexts. The four new review and contribution specialists and Skill Orchestration Design start at `0.1.0`.
- Internal contracts use independent semantic identities such as `agent-system-contract/v4`, `dynamic-workflow-plan/v1`, `convergence-plan/v1`, `workflow-plan/v1`, and `workflow-plan/v2`.
- Do not global-search/replace internal contract versions merely to match the package release.
- Release validation must fail when known package metadata diverges from `marketplace/catalog.json`.
