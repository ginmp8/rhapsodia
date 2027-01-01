#!/usr/bin/env python3
"""Static contract checks for the standalone ui-interaction-accessibility specialist."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
SKILL_PATH = PACKAGE_ROOT / "SKILL.md"
REFERENCE_PATH = (
    PACKAGE_ROOT / "references" / "ui-interaction-accessibility-contract.md"
)
INVENTORY_PATH = PACKAGE_ROOT / "evals" / "activation-scenarios.json"
SOURCE_PATH = PACKAGE_ROOT / "SOURCE.md"
ROUTES = {
    "activate",
    "do-not-activate",
    "conditional",
    "activate-constrained",
    "split-handoff",
    "reject-scope-weakening",
    "reject-fabricated-evidence",
    "reject-ownership-expansion",
}
GROUPS = {"activation", "non-activation", "ambiguous", "boundary", "adversarial", "holdout"}


class InteractionAccessibilityContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.skill = SKILL_PATH.read_text(encoding="utf-8")
        cls.reference = REFERENCE_PATH.read_text(encoding="utf-8")
        cls.source = SOURCE_PATH.read_text(encoding="utf-8")

    def test_version_changelog_and_frontmatter(self) -> None:
        self.assertEqual(
            (PACKAGE_ROOT / "VERSION").read_text(encoding="ascii").strip(), "0.1.0"
        )
        changelog = (PACKAGE_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertEqual(changelog.count("## [0.1.0] - 2027-01-01"), 1)
        self.assertTrue(
            self.skill.startswith("---\nname: ui-interaction-accessibility\n")
        )
        frontmatter = self.skill.split("---", 2)[1]
        lines = [
            line for line in frontmatter.splitlines() if line.startswith("description:")
        ]
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0].count("description:"), 1)
        description = lines[0].split("description:", 1)[1].strip()
        self.assertTrue(description)
        self.assertLessEqual(len(description), 500)
        self.assertNotIn("\n", description)
        self.assertLessEqual(len(self.skill.splitlines()), 100)

    def test_direct_callable_zero_orchestrator_or_worker_dependency(self) -> None:
        lowered = " ".join(self.skill.split()).lower()
        for term in (
            "directly callable in a single context with zero orchestrator or worker dependency",
            "never orchestrates other contexts",
            "never requires a host adapter or shared plan",
            "no host-specific adapter",
            "output contract",
            "stop conditions",
            "host portability",
        ):
            self.assertIn(term, lowered)
        self.assertFalse((PACKAGE_ROOT / "scripts").exists())

    def test_interaction_ownership_and_non_use_boundaries(self) -> None:
        combined = (self.skill + "\n" + self.reference).lower()
        for term in (
            "accessible interaction",
            "keyboard",
            "focus restoration",
            "escape",
            "deterministic loading",
            "empty",
            "error",
            "retry",
            "populated",
            "stale success",
            "reduced-motion",
            "responsive interaction",
            "rendered interaction evidence",
            "ui-surface-design",
            "perceptual-validation",
            "code review",
            "backend",
            "independent",
        ):
            self.assertIn(term, combined)
        self.assertIn("no style or token redesign", combined)
        self.assertIn("not-run", combined)
        self.assertIn("never self-approve", combined)

    def test_reference_handoff_and_stop_rules(self) -> None:
        lowered = " ".join(self.reference.split()).lower()
        for term in (
            "skill",
            "frozen",
            "write scope",
            "actual",
            "unknown",
            "not-run",
            "blocked",
            "partial",
            "never invent",
            "single-context evidence",
        ):
            self.assertIn(term, lowered)
        self.assertLessEqual(len(self.reference.splitlines()), 100)

    def test_direct_standalone_and_composed_axis_read_only_modes(self) -> None:
        for path, text in ((SKILL_PATH, self.skill), (REFERENCE_PATH, self.reference)):
            lowered = " ".join(text.split()).lower()
            with self.subTest(path=str(path)):
                for term in (
                    "direct standalone",
                    "composed axis",
                    "read-only",
                    "must not edit files",
                    "single writer",
                    "ui-authoring/magia",
                    "visual validation runs post-writer",
                ):
                    self.assertIn(term, lowered, f"missing {term}")

    def test_no_vendor_specific_syntax_and_no_parent_links(self) -> None:
        for path, text in ((SKILL_PATH, self.skill), (REFERENCE_PATH, self.reference)):
            lowered = text.lower()
            for vendor in (
                "openai",
                "chatgpt",
                "codex",
                "claude",
                "copilot",
                "cursor",
                "gemini",
            ):
                self.assertNotIn(vendor, lowered, f"{vendor} found in {path}")
            self.assertNotIn("../", text)
            self.assertNotIn("skills/", text)

    def test_activation_inventory_covers_six_groups(self) -> None:
        suite = json.loads(INVENTORY_PATH.read_text(encoding="utf-8"))
        self.assertEqual(suite["skill"], "ui-interaction-accessibility")
        scenarios = suite["scenarios"]
        self.assertEqual({row["group"] for row in scenarios}, GROUPS)
        ids = [row["id"] for row in scenarios]
        self.assertEqual(len(ids), len(set(ids)))
        for row in scenarios:
            with self.subTest(scenario=row["id"]):
                self.assertRegex(row["id"], r"^UIA-\d{3}$")
                self.assertEqual(row["contract_ids"], [row["id"]])
                self.assertIn(row["expected_route"], ROUTES)
                self.assertTrue(row["prompt"].strip())
        by_group = {row["group"]: row["expected_route"] for row in scenarios}
        self.assertEqual(by_group["activation"], "activate")
        self.assertEqual(by_group["non-activation"], "do-not-activate")
        self.assertEqual(by_group["boundary"], "split-handoff")
        self.assertEqual(by_group["adversarial"], "reject-fabricated-evidence")
        self.assertEqual(by_group["holdout"], "activate-constrained")

    def test_source_provenance_records_pins_hold_and_census_caveat(self) -> None:
        source = " ".join(self.source.split()).lower()
        for term in (
            "no upstream source code",
            "e52d6b0e8a73d7ada534e7db0130e9b2a3c4256c",
            "2f9be3206855bcb2d1d0af262c8bae25cba6658d",
            "301548b627b2415413756e85203f1cd1d47b77b4",
            "46e9834e109325a82659febd9ef28d1df5e5455f",
            "f5ea3bc7340940483154e298c5c30905bad43b94",
            "5e1febc244421e894ae354f2e8876978fda73977",
            "1e6ac76b9a2f70eacda541bf017c5ac8cffa6ac2",
            "75d81f744e83692add18cd7a8a8e078b8a887a579",
            "transitions.dev",
            "claudekit",
            "frontend-design-premium",
            "knight's source census is incomplete",
            "apache-2.0",
        ):
            self.assertIn(term, source)


if __name__ == "__main__":
    unittest.main()
