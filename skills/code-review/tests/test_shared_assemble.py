#!/usr/bin/env python3
"""Focused tests for canonical shared-sidecar assembly in code-review."""
from __future__ import annotations

import importlib.util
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

SHARED_TESTS_PATH = (
    REPO_ROOT
    / "skills"
    / "adaptive-workflow-orchestration"
    / "tests"
    / "test_orchestration_evidence.py"
)
_SHARED_SPEC = importlib.util.spec_from_file_location(
    "code_review_shared_orchestration_evidence_tests", SHARED_TESTS_PATH
)
assert _SHARED_SPEC is not None and _SHARED_SPEC.loader is not None
shared = importlib.util.module_from_spec(_SHARED_SPEC)
_SHARED_SPEC.loader.exec_module(shared)

SCOPE = {
    "repository": "example/repo",
    "base": "a" * 40,
    "head": "b" * 40,
    "diff_identity": "sha256:" + "c" * 64,
}
INPUT_SHA256 = "d" * 64
DEFAULT_SKILLS = {
    "standards": "code-standards-review",
    "spec": "pr-spec-delta-review",
}


def build_sidecar(
    *,
    axis_skills: dict[str, str] | None = None,
    scopes: dict[str, dict] | None = None,
    inputs: dict[str, str] | None = None,
    result_builders: dict | None = None,
) -> dict:
    skills = axis_skills or DEFAULT_SKILLS
    scopes = scopes or {"standards": dict(SCOPE), "spec": dict(SCOPE)}
    inputs = inputs or {"standards": INPUT_SHA256, "spec": INPUT_SHA256}
    axes = [
        shared.make_axis(axis_id, skills[axis_id], scope=scopes[axis_id], input_sha256=inputs[axis_id])
        for axis_id in ("standards", "spec")
    ]
    results = []
    for axis in axes:
        builder = (result_builders or {}).get(axis["axis_id"])
        results.append(builder(axis) if builder else shared.make_result(axis))
    return shared.seal(
        {
            "contract": "orchestration-evidence/v1",
            "workflow_plan": {
                "contract": "dynamic-workflow-plan/v1",
                "ref": "plan:code-review-01",
                "sha256": "1" * 64,
            },
            "domain_ledger": {
                "owner_skill": "code-review",
                "ref": "ledger:code-review-01",
            },
            "axis_plan_sha256": "",
            "axes": axes,
            "axis_results": results,
            "declared_status": "complete",
        }
    )


def error_codes(result: dict) -> set[str]:
    return {item["code"] for item in result["errors"]}


def reason_codes(result: dict) -> set[str]:
    return {item["code"] for item in result["reasons"]}


class SharedAssembleTests(unittest.TestCase):
    def test_valid_sidecar_is_complete_eligible_structural_only(self) -> None:
        result = oc.assemble_shared(build_sidecar())
        self.assertEqual(result["validation_status"], "pass")
        self.assertEqual(result["structural_outcome"], "complete-eligible")
        self.assertTrue(result["complete_eligible"])
        self.assertFalse(result["host_execution_verified"])
        self.assertEqual(result["errors"], [])

    def test_mismatched_axis_skill_is_rejected(self) -> None:
        swapped = {
            "standards": "pr-spec-delta-review",
            "spec": "code-standards-review",
        }
        result = oc.assemble_shared(build_sidecar(axis_skills=swapped))
        self.assertEqual(result["validation_status"], "fail")
        self.assertEqual(result["structural_outcome"], "invalid")
        self.assertFalse(result["complete_eligible"])
        self.assertFalse(result["host_execution_verified"])
        self.assertEqual(
            sum(1 for item in result["errors"] if item["code"] == "AXIS_SKILL_MISMATCH"),
            2,
        )

    def test_axis_scope_and_input_must_be_shared(self) -> None:
        different_scope = {
            "standards": dict(SCOPE),
            "spec": dict(SCOPE, head="e" * 40),
        }
        scope_result = oc.assemble_shared(build_sidecar(scopes=different_scope))
        self.assertEqual(scope_result["structural_outcome"], "invalid")
        self.assertIn("SCOPE_MISMATCH", error_codes(scope_result))
        input_result = oc.assemble_shared(
            build_sidecar(inputs={"standards": INPUT_SHA256, "spec": "f" * 64})
        )
        self.assertEqual(input_result["structural_outcome"], "invalid")
        self.assertIn("INPUT_MISMATCH", error_codes(input_result))

    def test_trace_replay_is_rejected(self) -> None:
        digest_replay = build_sidecar()
        digest_replay["axis_results"][1]["attempts"][0]["trace_evidence"]["sha256"] = (
            digest_replay["axis_results"][0]["attempts"][0]["trace_evidence"]["sha256"]
        )
        result = oc.assemble_shared(digest_replay)
        self.assertEqual(result["structural_outcome"], "invalid")
        self.assertIn("TRACE_DIGEST_COLLISION", error_codes(result))

        trace_replay = build_sidecar()
        trace_replay["axis_results"][1]["attempts"][0]["trace_evidence"] = json.loads(
            json.dumps(trace_replay["axis_results"][0]["attempts"][0]["trace_evidence"])
        )
        replay_result = oc.assemble_shared(trace_replay)
        self.assertEqual(replay_result["structural_outcome"], "invalid")
        self.assertIn("TRACE_BINDING_MISMATCH", error_codes(replay_result))

    def test_same_executor_for_required_axes_is_rejected(self) -> None:
        def shared_executor_result(axis: dict) -> dict:
            return shared.make_result(
                axis,
                attempts=[
                    shared.make_attempt(
                        axis,
                        attempt_id="attempt-spec",
                        executor_id="native-session-standards",
                    )
                ],
            )

        result = oc.assemble_shared(
            build_sidecar(result_builders={"spec": shared_executor_result})
        )
        self.assertEqual(result["structural_outcome"], "invalid")
        self.assertIn("EXECUTOR_IDENTITY_COLLISION", error_codes(result))
        self.assertFalse(result["complete_eligible"])
        self.assertFalse(result["host_execution_verified"])

    def test_missing_trace_propagates_partial(self) -> None:
        def missing_trace_result(axis: dict) -> dict:
            return shared.make_result(
                axis,
                attempts=[
                    shared.make_attempt(
                        axis,
                        attempt_id="attempt-spec",
                        trace=False,
                    )
                ],
            )

        result = oc.assemble_shared(
            build_sidecar(result_builders={"spec": missing_trace_result})
        )
        self.assertEqual(result["structural_outcome"], "partial")
        self.assertFalse(result["complete_eligible"])
        self.assertFalse(result["host_execution_verified"])
        self.assertIn("TRACE_MISSING", reason_codes(result))

    def test_unknown_adapter_propagates_blocked(self) -> None:
        def unknown_adapter_result(axis: dict) -> dict:
            return shared.make_result(
                axis,
                attempts=[
                    shared.make_attempt(
                        axis,
                        attempt_id="attempt-spec",
                        adapter_status="unknown",
                    )
                ],
            )

        result = oc.assemble_shared(
            build_sidecar(result_builders={"spec": unknown_adapter_result})
        )
        self.assertEqual(result["structural_outcome"], "blocked")
        self.assertFalse(result["complete_eligible"])
        self.assertFalse(result["host_execution_verified"])
        self.assertIn("ADAPTER_UNRESOLVED", reason_codes(result))

    def test_legacy_assemble_is_explicit_compatibility_only(self) -> None:
        plan = oc.build_logical_plan(SCOPE)
        capability = {
            "host": "host-a",
            "adapter": "primary-host",
            "supports_independent_contexts": True,
            "observed": True,
            "evidence": "trace://capability/host-a",
        }
        report = oc.assemble_report(plan, capability, [])
        self.assertTrue(report["legacy_compatibility"])
        self.assertFalse(report["satisfies_shared_required_coverage"])

    def test_cli_assemble_shared_propagates_structural_outcome(self) -> None:
        script = PACKAGE_ROOT / "scripts" / "orchestrator_contract.py"
        run = subprocess.run(
            [
                sys.executable,
                "-B",
                str(script),
                "assemble-shared",
                "--sidecar-json",
                json.dumps(build_sidecar()),
            ],
            cwd=PACKAGE_ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
        result = json.loads(run.stdout)
        self.assertEqual(result["structural_outcome"], "complete-eligible")
        self.assertFalse(result["host_execution_verified"])


if __name__ == "__main__":
    unittest.main()
