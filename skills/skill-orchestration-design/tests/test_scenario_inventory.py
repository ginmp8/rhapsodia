"""Check frozen evaluation fixture coverage without claiming behavior was executed."""

from __future__ import annotations

import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class ScenarioInventoryTests(unittest.TestCase):
    def load_suite(self, name: str) -> dict:
        return json.loads((ROOT / "evals" / name).read_text(encoding="utf-8"))

    def test_activation_fixture_has_boundary_groups_and_unique_prompts(self):
        suite = self.load_suite("activation-scenarios.json")
        rows = suite["scenarios"]
        self.assertEqual(suite["skill"], "skill-orchestration-design")
        self.assertEqual(suite["evidence_status"], "planned-not-executed")
        self.assertEqual(
            {row["group"] for row in rows},
            {"activation", "non-activation", "ambiguous", "boundary", "adversarial", "holdout"},
        )
        self.assertEqual(len({row["id"] for row in rows}), len(rows))
        self.assertTrue(all(row["prompt"].strip() for row in rows))
        self.assertTrue(all(row["contract_ids"] for row in rows))

    def test_semantic_fixture_covers_architecture_and_evidence_gates(self):
        suite = self.load_suite("semantic-scenarios.json")
        rows = suite["scenarios"]
        ids = {row["id"] for row in rows}
        required = {
            "cohesive-skill-keeps-single",
            "split-without-standalone-value-rejected",
            "net-new-package-routes-to-creator-juiced",
            "architecture-redesign-routes-to-creator-juiced",
            "responsibility-preserving-optimization-routes-to-booster",
            "split-requires-direct-and-composed-modes",
            "existing-router-reuse-preserves-direct-routes",
            "legacy-plan-contract-is-not-silently-upgraded",
            "required-workers-dispatch-before-wait",
            "required-direct-fallback-is-rejected",
            "optional-fallback-needs-prior-authorization-and-degraded-label",
            "missing-required-worker-blocks",
            "missing-required-trace-is-partial",
            "trace-replay-invalidates-attempt-evidence",
            "required-executor-reuse-invalidates-composition",
            "axis-plan-pin-and-host-binding-are-distinct",
            "shared-contract-terminology-is-preserved",
            "deterministic-collector-remains-authoritative",
            "distinct-agent-authority-routes-to-agent-design",
            "task-runtime-routes-to-adaptive-orchestration",
            "no-silent-capability-or-route-removal",
        }
        self.assertEqual(suite["skill"], "skill-orchestration-design")
        self.assertEqual(suite["evidence_status"], "planned-not-executed")
        self.assertTrue(required <= ids, f"missing scenarios: {sorted(required - ids)}")
        self.assertEqual(len(ids), len(rows))
        for row in rows:
            with self.subTest(scenario=row["id"]):
                self.assertIsInstance(row["expected"], dict)
                self.assertTrue(row["expected"])
                self.assertIsInstance(row["assertions"], list)
                self.assertTrue(row["assertions"])

    def test_hr_findings_are_characterized_separately_from_frozen_suites(self):
        suite = self.load_suite("hr-characterization.json")
        rows = suite["cases"]
        findings = {row["finding"] for row in rows}
        self.assertEqual(suite["evidence_status"], "supplied-findings-not-rerun")
        self.assertEqual(suite["source"]["prompt_text_included"], False)
        self.assertEqual(findings, {"B", "D", "E", "C", "J", "F", "I", "H"})
        self.assertEqual(len({row["id"] for row in rows}), len(rows))
        self.assertIn("original activation and semantic fixture files remain unchanged", suite["relationship_to_frozen_suites"])
        self.assertTrue(all(row["assertions"] for row in rows))


if __name__ == "__main__":
    unittest.main()
