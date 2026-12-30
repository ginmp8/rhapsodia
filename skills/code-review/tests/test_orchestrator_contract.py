#!/usr/bin/env python3
"""Tests for the code-review orchestrator contract and package compatibility."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PACKAGE_ROOT.parents[1]
sys.path.insert(0, str(PACKAGE_ROOT / "scripts"))
import orchestrator_contract as oc  # noqa: E402

SCOPE = {
    "repository": "example/repo",
    "base": "a" * 40,
    "head": "b" * 40,
    "diff_identity": "sha256:" + "c" * 64,
}


def make_receipt(plan: dict, axis: str, session_id: str, trace_id: str, status: str = "complete") -> dict:
    specialist = oc.AXIS_BY_ID[axis]["specialist"]
    return {
        "receipt_version": 1,
        "orchestrator_skill": "code-review",
        "axis": axis,
        "specialist_skill": specialist,
        "scope": plan["scope"],
        "input_digest": plan["input_digest"],
        "context": {
            "kind": "host-native-independent",
            "adapter": "observed-host-adapter",
            "observed": True,
            "session_id": session_id,
            "trace_id": trace_id,
        },
        "result": {"status": status, "report": axis + " report"},
    }


class PlanTests(unittest.TestCase):
    def test_plan_is_host_neutral_and_ordered(self) -> None:
        plan = oc.build_logical_plan(SCOPE)
        self.assertEqual(plan["contract_version"], "code-review-orchestration/v1")
        self.assertEqual([axis["axis"] for axis in plan["axes"]], ["standards", "spec"])
        self.assertEqual([axis["specialist"] for axis in plan["axes"]], ["code-standards-review", "pr-spec-delta-review"])
        self.assertTrue(all(axis["required"] for axis in plan["axes"]))
        serialized = json.dumps(plan, sort_keys=True).lower()
        for vendor in ("openai", "codex", "claude", "copilot", "cursor", "gemini"):
            self.assertNotIn(vendor, serialized)

    def test_plan_and_digest_are_deterministic_across_key_order(self) -> None:
        reversed_scope = dict(reversed(list(SCOPE.items())))
        first = oc.build_logical_plan(SCOPE)
        second = oc.build_logical_plan(reversed_scope)
        self.assertEqual(first, second)
        self.assertTrue(first["input_digest"].startswith("sha256:"))
        changed = dict(SCOPE, head="d" * 40)
        self.assertNotEqual(first["input_digest"], oc.build_logical_plan(changed)["input_digest"])
        changed_diff = dict(SCOPE, diff_identity="sha256:" + "e" * 64)
        self.assertNotEqual(first["input_digest"], oc.build_logical_plan(changed_diff)["input_digest"])

    def test_optional_scope_fields_are_preserved_in_digest(self) -> None:
        with_spec = dict(SCOPE, spec_sources=["issue-12"])
        plan = oc.build_logical_plan(with_spec)
        self.assertEqual(plan["scope"]["spec_sources"], ["issue-12"])
        self.assertNotEqual(plan["input_digest"], oc.build_logical_plan(SCOPE)["input_digest"])

    def test_plan_rejects_missing_or_empty_pinned_fields(self) -> None:
        for missing in oc.REQUIRED_SCOPE_KEYS:
            broken = dict(SCOPE)
            del broken[missing]
            with self.subTest(missing=missing):
                with self.assertRaises(ValueError):
                    oc.build_logical_plan(broken)
        with self.assertRaises(ValueError):
            oc.build_logical_plan(dict(SCOPE, head=" "))


class CapabilityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.plan = oc.build_logical_plan(SCOPE)

    def test_unobserved_static_metadata_cannot_dispatch(self) -> None:
        result = oc.evaluate_capability(
            self.plan,
            {"adapter": "static-only", "supports_independent_contexts": True, "observed": False},
        )
        self.assertEqual(result["dispatch"], "blocked")
        self.assertFalse(result["native_independent_contexts"])
        self.assertEqual({axis["dispatch"] for axis in result["axes"]}, {"blocked"})
        self.assertTrue(result["direct_fallback"]["allowed"])
        self.assertFalse(result["direct_fallback"]["satisfies_required_coverage"])

    def test_missing_or_unsupported_capability_blocks(self) -> None:
        missing = oc.evaluate_capability(self.plan, None)
        unsupported = oc.evaluate_capability(
            self.plan,
            {"adapter": "host", "supports_independent_contexts": False, "observed": True},
        )
        self.assertEqual(missing["dispatch"], "blocked")
        self.assertEqual(unsupported["dispatch"], "blocked")

    def test_observed_supported_capability_dispatches_both_axes(self) -> None:
        result = oc.evaluate_capability(
            self.plan,
            {"adapter": "host", "supports_independent_contexts": True, "observed": True},
        )
        self.assertEqual(result["dispatch"], "ready")
        self.assertTrue(result["native_independent_contexts"])
        self.assertEqual({axis["dispatch"] for axis in result["axes"]}, {"dispatch-required"})


class ReceiptAndAssemblyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.plan = oc.build_logical_plan(SCOPE)
        self.capability = {"adapter": "host", "supports_independent_contexts": True, "observed": True}

    def test_receipt_requires_each_identity_field(self) -> None:
        valid = make_receipt(self.plan, "standards", "session-a", "trace-a")
        self.assertEqual(oc.validate_receipt(valid, self.plan, "standards"), [])
        mutations = [
            ("receipt_version", 2),
            ("orchestrator_skill", "other"),
            ("axis", "spec"),
            ("specialist_skill", "wrong"),
            ("scope", dict(SCOPE, head="e" * 40)),
            ("input_digest", "sha256:" + "f" * 64),
        ]
        for field, value in mutations:
            broken = json.loads(json.dumps(valid))
            broken[field] = value
            with self.subTest(field=field):
                self.assertTrue(oc.validate_receipt(broken, self.plan, "standards"))
        broken_context = json.loads(json.dumps(valid))
        broken_context["context"].update({"observed": False, "session_id": "", "trace_id": ""})
        self.assertTrue(oc.validate_receipt(broken_context, self.plan, "standards"))
        broken_result = json.loads(json.dumps(valid))
        broken_result["result"] = {"status": "complete", "report": " "}
        self.assertTrue(oc.validate_receipt(broken_result, self.plan, "standards"))

    def test_two_distinct_observed_receipts_complete(self) -> None:
        standards = make_receipt(self.plan, "standards", "session-a", "trace-a")
        spec = make_receipt(self.plan, "spec", "session-b", "trace-b")
        report = oc.assemble_report(self.plan, self.capability, [standards, spec])
        self.assertEqual(report["status"], "complete")
        self.assertEqual(report["covered_axes"], ["standards", "spec"])
        self.assertEqual(report["missing_axes"], [])
        self.assertTrue(all(entry["valid"] for entry in report["receipts"]))

    def test_single_axis_is_partial_and_unavailable_capability_blocks(self) -> None:
        standards = make_receipt(self.plan, "standards", "session-a", "trace-a")
        partial = oc.assemble_report(self.plan, self.capability, [standards])
        self.assertEqual(partial["status"], "partial")
        self.assertEqual(partial["covered_axes"], ["standards"])
        self.assertEqual(partial["missing_axes"], ["spec"])
        blocked = oc.assemble_report(self.plan, None, [standards])
        self.assertEqual(blocked["status"], "blocked")
        self.assertEqual(blocked["covered_axes"], ["standards"])

    def test_shared_context_identity_invalidates_independence(self) -> None:
        standards = make_receipt(self.plan, "standards", "session-shared", "trace-a")
        spec = make_receipt(self.plan, "spec", "session-shared", "trace-b")
        report = oc.assemble_report(self.plan, self.capability, [standards, spec])
        self.assertEqual(report["status"], "partial")
        self.assertFalse(report["receipts"][1]["valid"])
        self.assertIn("not distinct", " ".join(report["receipts"][1]["errors"]))

    def test_non_complete_receipt_does_not_cover_axis(self) -> None:
        standards = make_receipt(self.plan, "standards", "session-a", "trace-a", "partial")
        spec = make_receipt(self.plan, "spec", "session-b", "trace-b")
        report = oc.assemble_report(self.plan, self.capability, [standards, spec])
        self.assertEqual(report["status"], "partial")
        self.assertEqual(report["covered_axes"], ["spec"])

    def test_legacy_receipts_and_reports_are_readable_not_coverage(self) -> None:
        legacy_receipt = {
            "skill": "code-standards-review",
            "scope": SCOPE,
            "result": {"status": "complete", "report": "old report"},
        }
        report = oc.assemble_report(
            self.plan,
            self.capability,
            [legacy_receipt],
            legacy_inputs=[{"skill": "code-review", "sections": ["Standards", "Spec"]}],
        )
        self.assertEqual(report["status"], "blocked")
        self.assertEqual(report["covered_axes"], [])
        self.assertEqual(report["legacy_inputs"][0]["skill"], "code-review")
        self.assertEqual(report["legacy_inputs"][1]["classification"], "legacy_non_independent")
        self.assertEqual(oc.classify_receipt(legacy_receipt), "legacy")
        self.assertEqual(
            oc.validate_receipt(legacy_receipt, self.plan, "standards"),
            ["legacy receipt is readable but cannot satisfy required coverage"],
        )

    def test_cli_plan_and_assemble_are_functional(self) -> None:
        script = PACKAGE_ROOT / "scripts" / "orchestrator_contract.py"
        plan_run = subprocess.run(
            [sys.executable, "-B", str(script), "plan", "--scope-json", json.dumps(SCOPE)],
            cwd=PACKAGE_ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
        cli_plan = json.loads(plan_run.stdout)
        self.assertEqual(cli_plan, self.plan)
        receipts = [
            make_receipt(cli_plan, "standards", "session-a", "trace-a"),
            make_receipt(cli_plan, "spec", "session-b", "trace-b"),
        ]
        assemble_run = subprocess.run(
            [
                sys.executable,
                "-B",
                str(script),
                "assemble",
                "--plan-json",
                plan_run.stdout,
                "--capability-json",
                json.dumps(self.capability),
                "--receipts-json",
                json.dumps(receipts),
            ],
            cwd=PACKAGE_ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
        report = json.loads(assemble_run.stdout)
        self.assertEqual(report["status"], "complete")
        self.assertEqual(report["contract_version"], "code-review-orchestration/v1")


class PackageContractTests(unittest.TestCase):
    def test_skill_preserves_legacy_terms_and_boundaries(self) -> None:
        skill = (PACKAGE_ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertLessEqual(len(skill.splitlines()), 100)
        for term in (
            "Standards",
            "Spec",
            "code-standards-review",
            "pr-spec-delta-review",
            "partial",
            "blocked",
            "observed host-native",
            "legacy_non_independent",
            "Host portability",
            "deterministic-pr-audit",
        ):
            self.assertIn(term, skill)
        self.assertIn("cannot satisfy required combined coverage", " ".join(skill.split()))

    def test_no_vendor_syntax_in_orchestrator_or_specialists(self) -> None:
        paths = [
            PACKAGE_ROOT / "SKILL.md",
            PACKAGE_ROOT / "references" / "orchestration-contract.md",
            PACKAGE_ROOT / "scripts" / "orchestrator_contract.py",
            REPO_ROOT / "skills" / "code-standards-review" / "SKILL.md",
            REPO_ROOT / "skills" / "code-standards-review" / "references" / "standards-review-contract.md",
            REPO_ROOT / "skills" / "pr-spec-delta-review" / "SKILL.md",
            REPO_ROOT / "skills" / "pr-spec-delta-review" / "references" / "spec-delta-contract.md",
        ]
        for path in paths:
            text = path.read_text(encoding="utf-8").lower()
            for vendor in ("openai", "chatgpt", "codex", "claude", "copilot", "cursor", "gemini"):
                self.assertNotIn(vendor, text, f"{vendor} found in {path}")

    def test_activation_suite_keeps_legacy_fields_and_six_groups(self) -> None:
        suite = json.loads((PACKAGE_ROOT / "evals" / "activation-scenarios.json").read_text(encoding="utf-8"))
        self.assertEqual(suite["schema"], "activation-scenarios/v1")
        self.assertIsInstance(suite["positive"], list)
        self.assertIsInstance(suite["negative"], list)
        self.assertEqual(suite["suite_version"], "1.0")
        self.assertEqual(
            {row["group"] for row in suite["scenarios"]},
            {"activation", "non-activation", "ambiguous", "boundary", "adversarial", "holdout"},
        )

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
