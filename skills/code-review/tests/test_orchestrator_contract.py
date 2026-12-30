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


def make_capability(
    host: str = "host-a",
    adapter: str = "primary-host",
    observed: bool = True,
    supports: bool = True,
    evidence: str = "trace://capability/host-a",
) -> dict:
    return {
        "host": host,
        "adapter": adapter,
        "supports_independent_contexts": supports,
        "observed": observed,
        "evidence": evidence,
    }


def make_receipt(
    plan: dict,
    axis: str,
    session_id: str,
    trace_id: str,
    status: str = "complete",
    host: str = "host-a",
    adapter: str = "primary-host",
    kind: str = "host-native-independent",
    trace_digest: str | None = None,
    result_observed: bool = True,
    result_evidence: str | None = None,
) -> dict:
    specialist = oc.AXIS_BY_ID[axis]["specialist"]
    return {
        "receipt_version": 1,
        "orchestrator_skill": "code-review",
        "axis": axis,
        "specialist_skill": specialist,
        "scope": plan["scope"],
        "input_digest": plan["input_digest"],
        "context": {
            "kind": kind,
            "host": host,
            "adapter": adapter,
            "observed": True,
            "session_id": session_id,
            "trace_id": trace_id,
            "trace_digest": trace_digest or oc.sha256_digest(trace_id),
        },
        "result": {
            "status": status,
            "report": axis + " report",
            "observed": result_observed,
            "evidence": result_evidence or ("trace://result/" + trace_id),
        },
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
            make_capability(adapter="static-only", observed=False),
            direct_fallback_requested=True,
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
            make_capability(adapter="host", supports=False),
        )
        self.assertEqual(missing["dispatch"], "blocked")
        self.assertEqual(unsupported["dispatch"], "blocked")

    def test_observed_supported_capability_dispatches_both_axes(self) -> None:
        result = oc.evaluate_capability(self.plan, make_capability(adapter="host"))
        self.assertEqual(result["dispatch"], "ready")
        self.assertTrue(result["native_independent_contexts"])
        self.assertEqual({axis["dispatch"] for axis in result["axes"]}, {"dispatch-required"})

    def test_capability_requires_identified_host_adapter_and_observed_evidence(self) -> None:
        base = make_capability(host="host-b", adapter="second-host")
        for field in ("host", "adapter", "evidence"):
            missing = dict(base)
            del missing[field]
            with self.subTest(missing=field):
                result = oc.evaluate_capability(self.plan, missing)
                self.assertEqual(result["dispatch"], "blocked")
                self.assertFalse(result["native_independent_contexts"])
                self.assertEqual({axis["dispatch"] for axis in result["axes"]}, {"blocked"})
        blank = dict(base, adapter=" ")
        self.assertEqual(oc.evaluate_capability(self.plan, blank)["dispatch"], "blocked")

    def test_direct_fallback_requires_explicit_request_and_never_satisfies_coverage(self) -> None:
        capability = make_capability(host="host-b", adapter="second-host")
        capability.pop("adapter")
        default = oc.evaluate_capability(self.plan, capability)
        self.assertFalse(default["direct_fallback"]["allowed"])
        self.assertFalse(default["direct_fallback"]["requested"])
        self.assertFalse(default["direct_fallback"]["satisfies_required_coverage"])
        truthy_string = oc.evaluate_capability(
            self.plan, capability, direct_fallback_requested="yes"
        )
        self.assertFalse(truthy_string["direct_fallback"]["allowed"])
        explicit = oc.evaluate_capability(
            self.plan, capability, direct_fallback_requested=True
        )
        self.assertEqual(explicit["dispatch"], "blocked")
        self.assertTrue(explicit["direct_fallback"]["allowed"])
        self.assertTrue(explicit["direct_fallback"]["requested"])
        self.assertFalse(explicit["direct_fallback"]["satisfies_required_coverage"])
        self.assertEqual({axis["dispatch"] for axis in explicit["axes"]}, {"blocked"})


class ReceiptAndAssemblyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.plan = oc.build_logical_plan(SCOPE)
        self.capability = make_capability()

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

    def test_receipt_requires_host_adapter_trace_digest_and_observed_result_evidence(self) -> None:
        valid = make_receipt(self.plan, "standards", "session-a", "trace-a")
        self.assertEqual(oc.validate_receipt(valid, self.plan, "standards"), [])
        mutations = [
            ("context", "host", None),
            ("context", "adapter", " "),
            ("context", "session_id", ""),
            ("context", "trace_id", ""),
            ("context", "trace_digest", None),
            ("context", "trace_digest", "sha256:not-a-digest"),
            ("result", "observed", False),
            ("result", "evidence", ""),
        ]
        for section, field, value in mutations:
            broken = json.loads(json.dumps(valid))
            if value is None:
                broken[section].pop(field)
            else:
                broken[section][field] = value
            with self.subTest(section=section, field=field):
                self.assertTrue(oc.validate_receipt(broken, self.plan, "standards"))
        missing_digest_report = oc.assemble_report(
            self.plan,
            self.capability,
            [
                make_receipt(self.plan, "standards", "session-a", "trace-a", trace_digest="sha256:bad"),
                make_receipt(self.plan, "spec", "session-b", "trace-b"),
            ],
        )
        self.assertEqual(missing_digest_report["status"], "partial")
        self.assertEqual(missing_digest_report["covered_axes"], ["spec"])
        self.assertEqual(missing_digest_report["runtime_authenticity"], "not-established")

    def test_cross_host_receipts_do_not_satisfy_second_host_capability(self) -> None:
        second_host = make_capability(host="host-b", adapter="second-host")
        standards = make_receipt(
            self.plan, "standards", "session-a", "trace-a", host="host-a", adapter="primary-host"
        )
        spec = make_receipt(
            self.plan, "spec", "session-b", "trace-b", host="host-a", adapter="primary-host"
        )
        report = oc.assemble_report(self.plan, second_host, [standards, spec], None)
        self.assertEqual(report["status"], "blocked")
        self.assertEqual(report["covered_axes"], [])
        self.assertEqual(report["missing_axes"], ["standards", "spec"])
        self.assertFalse(any(entry["valid"] for entry in report["receipts"]))
        self.assertTrue(
            any(
                "does not match pinned observed capability" in " ".join(entry["errors"])
                for entry in report["receipts"]
            )
        )
        self.assertEqual(report["host_coverage"]["host-b"]["covered_axes"], [])
        self.assertEqual(report["host_coverage"]["host-b"]["adapter"], "second-host")
        self.assertEqual(report["host_coverage"]["host-b"]["missing_axes"], ["standards", "spec"])

    def test_forged_or_malformed_plan_is_rejected_even_with_matching_receipts(self) -> None:
        forged = json.loads(json.dumps(self.plan))
        forged["input_digest"] = "forged"
        matched = [
            make_receipt(forged, "standards", "session-a", "trace-a"),
            make_receipt(forged, "spec", "session-b", "trace-b"),
        ]
        with self.assertRaises(ValueError):
            oc.assemble_report(forged, self.capability, matched)
        with self.assertRaises(ValueError):
            oc.evaluate_capability(forged, self.capability)
        with self.assertRaises(ValueError):
            oc.validate_receipt(matched[0], forged, "standards")
        wrong_format = json.loads(json.dumps(self.plan))
        wrong_format["input_digest"] = "sha256:" + "0" * 64
        with self.assertRaises(ValueError):
            oc.assemble_report(
                wrong_format,
                self.capability,
                [
                    make_receipt(wrong_format, "standards", "session-a", "trace-a"),
                    make_receipt(wrong_format, "spec", "session-b", "trace-b"),
                ],
            )
        bad_axes = json.loads(json.dumps(self.plan))
        bad_axes["axes"][0]["required"] = False
        with self.assertRaises(ValueError):
            oc.assemble_report(bad_axes, self.capability, matched)
        stale_scope = json.loads(json.dumps(self.plan))
        stale_scope["scope"]["head"] = "e" * 40
        with self.assertRaises(ValueError):
            oc.assemble_report(stale_scope, self.capability, matched)
        extra_scope = json.loads(json.dumps(self.plan))
        extra_scope["scope"]["unpinned"] = "value"
        with self.assertRaises(ValueError):
            oc.assemble_report(extra_scope, self.capability, matched)

    def test_direct_and_primary_receipts_cannot_fill_second_required_cell_for_second_host(self) -> None:
        second_host = make_capability(host="host-b", adapter="second-host")
        standards = make_receipt(self.plan, "standards", "session-a", "trace-a", host="host-b", adapter="second-host")
        direct_spec = make_receipt(
            self.plan,
            "spec",
            "session-b",
            "trace-b",
            host="host-b",
            adapter="second-host",
            kind="direct-standalone",
        )
        primary_spec = make_receipt(
            self.plan, "spec", "session-c", "trace-c", host="host-a", adapter="primary-host"
        )
        report = oc.assemble_report(self.plan, second_host, [standards, direct_spec, primary_spec])
        self.assertEqual(report["status"], "partial")
        self.assertEqual(report["covered_axes"], ["standards"])
        self.assertEqual(report["missing_axes"], ["spec"])
        self.assertTrue(report["receipts"][0]["valid"])
        self.assertFalse(report["receipts"][1]["valid"])
        self.assertFalse(report["receipts"][2]["valid"])

    def test_semantic_dedup_is_separate_from_attempt_identity(self) -> None:
        first = make_receipt(self.plan, "standards", "session-a", "trace-a")
        retry = make_receipt(self.plan, "standards", "session-b", "trace-b")
        spec = make_receipt(self.plan, "spec", "session-c", "trace-c")
        self.assertEqual(
            oc.semantic_identity(first, self.plan),
            oc.semantic_identity(retry, self.plan),
        )
        self.assertNotEqual(oc.attempt_identity(first), oc.attempt_identity(retry))
        report = oc.assemble_report(self.plan, self.capability, [first, retry, spec])
        self.assertEqual(report["status"], "complete")
        self.assertEqual(report["receipts"][1]["semantic_duplicate_of"], 0)
        self.assertNotIn("not distinct", " ".join(report["receipts"][1]["errors"]))
        self.assertEqual(report["semantic_units"]["standards"], 1)
        self.assertEqual(report["semantic_units"]["spec"], 1)
        replayed = make_receipt(
            self.plan,
            "spec",
            "session-d",
            "trace-a",
            trace_digest=first["context"]["trace_digest"],
        )
        replayed_report = oc.assemble_report(self.plan, self.capability, [first, spec, replayed])
        self.assertFalse(replayed_report["receipts"][2]["valid"])
        self.assertIn("not distinct", " ".join(replayed_report["receipts"][2]["errors"]))

    def test_semantic_scenario_key_ignores_result_wording_and_status(self) -> None:
        partial = make_receipt(self.plan, "standards", "session-a", "trace-a", "partial")
        partial["result"]["report"] = "first wording with partial evidence"
        retry = make_receipt(self.plan, "standards", "session-b", "trace-b", "complete")
        retry["result"]["report"] = "different wording and status"
        spec = make_receipt(self.plan, "spec", "session-c", "trace-c")
        self.assertEqual(
            oc.semantic_identity(partial, self.plan),
            oc.semantic_identity(retry, self.plan),
        )
        self.assertNotEqual(oc.attempt_identity(partial), oc.attempt_identity(retry))
        report = oc.assemble_report(self.plan, self.capability, [partial, retry, spec])
        self.assertEqual(report["status"], "complete")
        self.assertTrue(all(entry["valid"] for entry in report["receipts"]))
        self.assertEqual(report["receipts"][1]["semantic_duplicate_of"], 0)
        self.assertEqual(report["semantic_units"]["standards"], 1)
        standards_checks = [
            check for check in report["receipt_checks"] if check["axis"] == "standards"
        ]
        self.assertEqual([check["status"] for check in standards_checks], ["partial", "complete"])
        self.assertNotEqual(
            standards_checks[0]["attempt_identity"],
            standards_checks[1]["attempt_identity"],
        )
        partial_retry = make_receipt(self.plan, "standards", "session-b", "trace-b", "partial")
        partial_retry["result"]["report"] = "another wording, still partial"
        partial_report = oc.assemble_report(
            self.plan, self.capability, [partial, partial_retry, spec]
        )
        self.assertEqual(partial_report["status"], "partial")
        self.assertEqual(partial_report["covered_axes"], ["spec"])
        self.assertFalse(
            partial_report["host_coverage"]["host-a"]["required_coverage"]["standards"]
        )
        self.assertEqual(partial_report["semantic_units"]["standards"], 1)
        self.assertEqual(partial_report["receipts"][1]["semantic_duplicate_of"], 0)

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
