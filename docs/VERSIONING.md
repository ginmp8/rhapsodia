# Versioning

RhapsodIA distinguishes **package release version** from **internal semantic contract version**.

- Package/marketplace/plugin metadata for this source candidate is `0.21.0`.
- The catalog contains 96 skills and eight native profiles. Skill releases follow their own `VERSION` and `CHANGELOG.md` where tracked. UI Authoring is `0.2.0` with standalone UI Surface Design and UI Interaction Accessibility at `0.1.0`, and Video Transcript is `1.1.0`.
- Internal contracts use independent semantic identities such as `agent-system-contract/v4`, `dynamic-workflow-plan/v1`, `convergence-plan/v1`, `workflow-plan/v1`, and `workflow-plan/v2`.
- Do not global-search/replace internal contract versions merely to match the package release.
- Release validation must fail when known package metadata diverges from `marketplace/catalog.json`.

See [ADR 0001: Retain individual skill release versioning](adr/0001-individual-skill-versioning.md) for the accepted decision and rationale.
