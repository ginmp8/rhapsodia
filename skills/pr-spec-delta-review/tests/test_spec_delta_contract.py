#!/usr/bin/env python3
"""Tests for the direct Spec delta specialist contract and quality gate."""
from __future__ import annotations

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PACKAGE_ROOT.parents[1]
ROUTES = {
    "activate", "do-not-activate", "conditional", "activate-constrained", "split-handoff",
    "reject-scope-weakening", "reject-fabricated-evidence", "reject-ownership-expansion",
}
GROUPS = {"activation", "non-activation", "ambiguous", "boundary", "adversarial", "holdout"}


class SpecDeltaContractTests(unittest.TestCase):
    def test_frontmatter_is_portable_and_scoped(self) -> None:
        text = (PACKAGE_ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\nname: pr-spec-delta-review\n"))
        match = re.search(r'^description: "(.*)"$', text.split("---", 2)[1], flags=re.M)
        self.assertIsNotNone(match)
        description = match.group(1)
        self.assertLessEqual(len(description), 500)
        for term in ("Spec-axis", "frozen", "implemented", "not for"):
            self.assertIn(term, description)
        self.assertLessEqual(len(text.splitlines()), 100)

    def test_direct_standalone_with_zero_worker_or_adapter_dependency(self) -> None:
        text = " ".join((PACKAGE_ROOT / "SKILL.md").read_text(encoding="utf-8").split())
        for term in (
            "directly callable in a single context",
            "zero worker or orchestrator",
            "never orchestrates other contexts",
            "never requires a particular",
            "standalone output is one-context evidence",
        ):
            self.assertIn(term.lower(), text.lower())

    def test_boundaries_avoid_duplicate_extraction_audit_and_grading(self) -> None:
        text = (PACKAGE_ROOT / "SKILL.md").read_text(encoding="utf-8")
        for owner in (
            "spec-criteria-extractor",
            "audit-spec-implementation",
            "code-standards-review",
            "secure-code-review",
            "bug-security-hunter",
            "deterministic-pr-audit",
            "Magia",
        ):
            self.assertIn(owner, text)
        self.assertIn("consumes supplied normative text", " ".join(text.split()).lower())

    def test_contract_covers_all_delta_classes_and_stop_states(self) -> None:
        contract = (PACKAGE_ROOT / "references" / "spec-delta-contract.md").read_text(encoding="utf-8")
        lowered = " ".join(contract.split()).lower()
        for term in (
            "implemented", "missing", "partial", "unrequested", "contradicted",
            "skill", "scope", "input_digest", "result.status", "complete", "blocked",
            "unverified", "not invented criteria", "never fabricate session/trace identity",
            "single-context output", "audit-spec-implementation", "deterministic-pr-audit",
        ):
            self.assertIn(term, lowered)
        self.assertIn("Require pinned", contract)
        self.assertIn("original requirement/issue text", contract)

    def test_no_vendor_specific_syntax_in_specialist_core(self) -> None:
        paths = [
            PACKAGE_ROOT / "SKILL.md",
            PACKAGE_ROOT / "references" / "spec-delta-contract.md",
        ]
        for path in paths:
            text = path.read_text(encoding="utf-8").lower()
            for vendor in ("openai", "chatgpt", "codex", "claude", "copilot", "cursor", "gemini"):
                self.assertNotIn(vendor, text, f"{vendor} found in {path}")

    def test_activation_suite_covers_six_groups_and_valid_contracts(self) -> None:
        suite = json.loads((PACKAGE_ROOT / "evals" / "activation-scenarios.json").read_text(encoding="utf-8"))
        self.assertTrue(suite["suite_version"])
        self.assertEqual({row["group"] for row in suite["scenarios"]}, GROUPS)
        for row in suite["scenarios"]:
            self.assertRegex(row["id"], r"^PSD-\d{3}$")
            self.assertEqual(row["contract_ids"], [row["id"]])
            self.assertIn(row["expected_route"], ROUTES)
            self.assertTrue(row["prompt"].strip())
        routes = {row["group"]: row["expected_route"] for row in suite["scenarios"]}
        self.assertEqual(routes["non-activation"], "do-not-activate")
        self.assertEqual(routes["boundary"], "split-handoff")
        self.assertEqual(routes["adversarial"], "reject-fabricated-evidence")

    def test_version_and_changelog_match(self) -> None:
        version = (PACKAGE_ROOT / "VERSION").read_text(encoding="utf-8").strip()
        changelog = (PACKAGE_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertEqual(version, "0.1.0")
        self.assertIn(f"## [{version}]", changelog)

    def test_juiced_quality_gate_passes_when_repo_validator_present(self) -> None:
        validator = REPO_ROOT / "skills" / "skill-creator-juiced" / "scripts" / "juiced_quality_gate.py"
        if not validator.is_file():
            self.skipTest("repo skill-creator-juiced validator not installed beside package")
        run = subprocess.run(
            [sys.executable, "-B", str(validator), str(PACKAGE_ROOT), "--profile", "openai", "--hosts", "all"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertEqual(json.loads(run.stdout)["status"], "pass")


if __name__ == "__main__":
    unittest.main()
