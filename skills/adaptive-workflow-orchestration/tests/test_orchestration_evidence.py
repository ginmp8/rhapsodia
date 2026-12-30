from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/validate_orchestration_evidence.py"
SCHEMA_PATH = ROOT / "schemas/orchestration-evidence-v1.schema.json"
SPEC = importlib.util.spec_from_file_location("validate_orchestration_evidence", SCRIPT)
validator = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(validator)


def make_axis(axis_id: str, skill: str, *, scope: dict | None = None,
              input_sha256: str = "a" * 64, mode: str = "REQUIRED",
              separation: str = "distinct-native-executor",
              fallback: str = "none", applicability: str = "applicable") -> dict:
    scope = scope or {"surface": axis_id}
    axis = {
        "axis_id": axis_id,
        "applicability": applicability,
        "applicability_rationale": f"Review scope for {axis_id} is defined by the owner.",
        "mode": mode,
        "skill": skill,
        "scope": scope,
        "input_sha256": input_sha256,
        "logical_task_id": f"logical-{axis_id}",
        "dedup_key_sha256": validator.task_dedup_key(skill, scope, input_sha256),
        "executor_separation": separation,
        "fallback_policy": fallback,
    }
    if applicability == "not-applicable":
        axis["applicability_evidence"] = {"ref": f"evidence:{axis_id}", "sha256": "c" * 64}
    return axis


def make_attempt(axis: dict, *, attempt_id: str, attempt_number: int = 1,
                 route: str = "native-worker", executor_id: str | None = None,
                 adapter_status: str = "recognized", output_status: str = "complete",
                 trace: bool = True) -> dict:
    native_route = route == "native-worker"
    return {
        "attempt_id": attempt_id,
        "attempt_number": attempt_number,
        "logical_task_id": axis["logical_task_id"],
        "dedup_key_sha256": axis["dedup_key_sha256"],
        "route": route,
        "native_executor_identity": (executor_id or f"native-session-{axis['axis_id']}") if native_route else None,
        "adapter_ref": "adapter-contract:synthetic/v1" if native_route else None,
        "adapter_status": adapter_status if native_route else "not-applicable",
        "trace_evidence": {"ref": f"trace:{attempt_id}", "sha256": "d" * 64} if trace else None,
        "output_status": output_status,
        "output_sha256": "e" * 64 if output_status == "complete" else "f" * 64,
    }


def make_result(axis: dict, *, attempts: list[dict] | None = None, status: str = "complete") -> dict:
    attempts = attempts or [make_attempt(axis, attempt_id=f"attempt-{axis['axis_id']}")]
    return {
        "axis_id": axis["axis_id"],
        "logical_task_id": axis["logical_task_id"],
        "status": status,
        "attempts": attempts,
    }


def seal(document: dict) -> dict:
    document["axis_plan_sha256"] = validator.digest(document["axes"])
    return document


def make_document() -> dict:
    axes = [make_axis("SEC-02", "authentication-session-security")]
    return seal({
        "contract": "orchestration-evidence/v1",
        "workflow_plan": {
            "contract": "dynamic-workflow-plan/v1",
            "ref": "plan:sample-01",
            "sha256": "1" * 64,
        },
        "domain_ledger": {
            "owner_skill": "application-security-audit",
            "ref": "ledger:audit-01",
        },
        "axis_plan_sha256": "",
        "axes": axes,
        "axis_results": [make_result(axes[0])],
        "declared_status": "complete",
    })


class OrchestrationEvidenceTests(unittest.TestCase):
    def test_complete_is_structurally_eligible_but_not_host_verified(self):
        result = validator.validate_document(make_document())
        self.assertEqual(result["validation_status"], "pass")
        self.assertEqual(result["structural_outcome"], "complete-eligible")
        self.assertFalse(result["host_execution_verified"])

    def test_planned_required_axis_is_not_execution_evidence(self):
        document = make_document()
        document["axis_results"] = []
        document["declared_status"] = "planned"
        result = validator.validate_document(seal(document))
        self.assertEqual(result["structural_outcome"], "planned")
        self.assertFalse(result["complete_eligible"])

    def test_existing_plan_contract_versions_remain_sidecar_compatible(self):
        for contract in ("dynamic-workflow-plan/v1", "workflow-plan/v1", "workflow-plan/v2"):
            document = make_document()
            document["workflow_plan"]["contract"] = contract
            self.assertEqual(validator.validate_document(document)["structural_outcome"], "complete-eligible")

    def test_dedup_key_changes_with_skill_scope_or_input(self):
        base = validator.task_dedup_key("authentication-session-security", {"surface": "login"}, "a" * 64)
        self.assertNotEqual(base, validator.task_dedup_key("authorization-tenant-security", {"surface": "login"}, "a" * 64))
        self.assertNotEqual(base, validator.task_dedup_key("authentication-session-security", {"surface": "admin"}, "a" * 64))
        self.assertNotEqual(base, validator.task_dedup_key("authentication-session-security", {"surface": "login"}, "b" * 64))

    def test_missing_input_digest_is_invalid(self):
        document = make_document()
        document["axes"][0].pop("input_sha256")
        result = validator.validate_document(seal(document))
        self.assertEqual(result["validation_status"], "fail")
        self.assertIn("INPUT_DIGEST", {item["code"] for item in result["errors"]})

    def test_required_axis_cannot_downgrade_to_direct_specialist(self):
        document = make_document()
        axis = document["axes"][0]
        attempt = make_attempt(axis, attempt_id="attempt-direct", route="direct-specialist")
        document["axis_results"] = [make_result(axis, attempts=[attempt])]
        result = validator.validate_document(seal(document))
        self.assertEqual(result["structural_outcome"], "blocked")
        self.assertIn("REQUIRED_DIRECT_ROUTE", {item["code"] for item in result["reasons"]})

    def test_optional_direct_fallback_must_be_explicit(self):
        document = make_document()
        axis = make_axis("OPTIONAL-1", "web-input-output-security", mode="OPTIONAL", fallback="none",
                         separation="same-executor-allowed")
        document["axes"] = [axis]
        document["axis_results"] = [make_result(
            axis, attempts=[make_attempt(axis, attempt_id="attempt-direct", route="direct-specialist")])]
        result = validator.validate_document(seal(document))
        self.assertEqual(result["structural_outcome"], "blocked")
        self.assertIn("FALLBACK_NOT_ALLOWED", {item["code"] for item in result["reasons"]})

    def test_explicit_optional_direct_fallback_is_recorded_but_not_required_coverage(self):
        document = make_document()
        optional = make_axis("OPTIONAL-1", "web-input-output-security", mode="OPTIONAL",
                             fallback="direct-specialist", separation="same-executor-allowed")
        document["axes"].append(optional)
        document["axis_results"].append(make_result(
            optional, attempts=[make_attempt(optional, attempt_id="optional-direct", route="direct-specialist")]))
        result = validator.validate_document(seal(document))
        self.assertEqual(result["structural_outcome"], "complete-eligible")
        self.assertFalse(result["host_execution_verified"])

    def test_missing_optional_result_prevents_aggregate_completion(self):
        document = make_document()
        optional = make_axis("OPTIONAL-1", "web-input-output-security", mode="OPTIONAL",
                             fallback="direct-specialist", separation="same-executor-allowed")
        document["axes"].append(optional)
        result = validator.validate_document(seal(document))
        self.assertEqual(result["structural_outcome"], "partial")
        self.assertIn("APPLICABLE_RESULT_MISSING", {item["code"] for item in result["reasons"]})

    def test_partial_optional_result_prevents_aggregate_completion(self):
        document = make_document()
        optional = make_axis("OPTIONAL-1", "web-input-output-security", mode="OPTIONAL",
                             fallback="direct-specialist", separation="same-executor-allowed")
        document["axes"].append(optional)
        document["axis_results"].append(make_result(
            optional,
            attempts=[make_attempt(optional, attempt_id="optional-partial", output_status="partial")],
            status="partial",
        ))
        result = validator.validate_document(seal(document))
        self.assertEqual(result["structural_outcome"], "partial")
        self.assertIn("AXIS_PARTIAL", {item["code"] for item in result["reasons"]})

    def test_optional_not_run_requires_explicit_reason(self):
        document = make_document()
        optional = make_axis("OPTIONAL-1", "web-input-output-security", mode="OPTIONAL",
                             fallback="direct-specialist", separation="same-executor-allowed")
        document["axes"].append(optional)
        document["axis_results"].append({
            "axis_id": optional["axis_id"], "logical_task_id": optional["logical_task_id"],
            "status": "not-run", "attempts": [],
        })
        result = validator.validate_document(seal(document))
        self.assertEqual(result["validation_status"], "fail")
        self.assertIn("RESULT_REASON", {item["code"] for item in result["errors"]})

    def test_mode_is_bound_before_dispatch_by_axis_plan_digest(self):
        document = make_document()
        document["axes"][0]["mode"] = "OPTIONAL"
        result = validator.validate_document(document)
        self.assertEqual(result["validation_status"], "fail")
        self.assertIn("AXIS_PLAN_DIGEST_MISMATCH", {item["code"] for item in result["errors"]})

    def test_explicit_optional_fallback_does_not_cover_missing_required_axis(self):
        document = make_document()
        required = document["axes"][0]
        optional = make_axis("OPTIONAL-1", "web-input-output-security", mode="OPTIONAL",
                             fallback="direct-specialist", separation="same-executor-allowed")
        document["axes"].append(optional)
        document["axis_results"] = [make_result(
            optional, attempts=[make_attempt(optional, attempt_id="optional-direct", route="direct-specialist")])]
        result = validator.validate_document(seal(document))
        self.assertEqual(result["structural_outcome"], "blocked")
        self.assertIn("REQUIRED_RESULT_MISSING", {item["code"] for item in result["reasons"]})
        self.assertEqual(required["mode"], "REQUIRED")

    def test_missing_trace_makes_complete_result_partial(self):
        document = make_document()
        axis = document["axes"][0]
        attempt = make_attempt(axis, attempt_id="attempt-no-trace", trace=False)
        document["axis_results"] = [make_result(axis, attempts=[attempt])]
        result = validator.validate_document(seal(document))
        self.assertEqual(result["structural_outcome"], "partial")
        self.assertIn("TRACE_MISSING", {item["code"] for item in result["reasons"]})

    def test_unknown_host_adapter_blocks_required_axis(self):
        document = make_document()
        axis = document["axes"][0]
        attempt = make_attempt(axis, attempt_id="attempt-unknown", adapter_status="unknown")
        document["axis_results"] = [make_result(axis, attempts=[attempt])]
        result = validator.validate_document(seal(document))
        self.assertEqual(result["structural_outcome"], "blocked")
        self.assertIn("ADAPTER_UNRESOLVED", {item["code"] for item in result["reasons"]})

    def test_distinct_executor_identity_collision_blocks_independent_axes(self):
        document = make_document()
        first = document["axes"][0]
        second = make_axis("SEC-03", "authorization-tenant-security")
        document["axes"].append(second)
        document["axis_results"].append(make_result(
            second, attempts=[make_attempt(second, attempt_id="attempt-SEC-03",
                                           executor_id=f"native-session-{first['axis_id']}")]))
        result = validator.validate_document(seal(document))
        self.assertEqual(result["structural_outcome"], "blocked")
        self.assertIn("EXECUTOR_IDENTITY_COLLISION", {item["code"] for item in result["reasons"]})

    def test_optional_axis_distinct_executor_policy_is_enforced(self):
        document = make_document()
        required = document["axes"][0]
        optional = make_axis("OPTIONAL-1", "web-input-output-security", mode="OPTIONAL",
                             fallback="none", separation="distinct-native-executor")
        document["axes"].append(optional)
        document["axis_results"].append(make_result(
            optional, attempts=[make_attempt(optional, attempt_id="optional-collision",
                                             executor_id=f"native-session-{required['axis_id']}")]))
        result = validator.validate_document(seal(document))
        self.assertEqual(result["structural_outcome"], "blocked")
        self.assertIn("EXECUTOR_IDENTITY_COLLISION", {item["code"] for item in result["reasons"]})

    def test_same_executor_allowed_can_reuse_native_identity(self):
        document = make_document()
        required = document["axes"][0]
        required["executor_separation"] = "same-executor-allowed"
        optional = make_axis("OPTIONAL-1", "web-input-output-security", mode="OPTIONAL",
                             fallback="none", separation="same-executor-allowed")
        document["axes"].append(optional)
        document["axis_results"].append(make_result(
            optional, attempts=[make_attempt(optional, attempt_id="optional-reuse",
                                             executor_id=f"native-session-{required['axis_id']}")]))
        result = validator.validate_document(seal(document))
        self.assertEqual(result["structural_outcome"], "complete-eligible")

    def test_retry_keeps_logical_and_dedup_identity_but_changes_attempt_id(self):
        document = make_document()
        axis = document["axes"][0]
        first = make_attempt(axis, attempt_id="attempt-1", attempt_number=1, output_status="partial")
        second = make_attempt(axis, attempt_id="attempt-2", attempt_number=2)
        result = validator.validate_document(seal({
            **document,
            "axis_results": [make_result(axis, attempts=[first, second])],
        }))
        self.assertEqual(result["structural_outcome"], "complete-eligible")
        self.assertEqual(first["logical_task_id"], second["logical_task_id"])
        self.assertEqual(first["dedup_key_sha256"], second["dedup_key_sha256"])
        self.assertNotEqual(first["attempt_id"], second["attempt_id"])

    def test_duplicate_dedup_key_is_rejected_as_duplicate_logical_work(self):
        document = make_document()
        first = document["axes"][0]
        duplicate = copy.deepcopy(first)
        duplicate["axis_id"] = "SEC-02-duplicate"
        duplicate["logical_task_id"] = "logical-duplicate"
        document["axes"].append(duplicate)
        result = validator.validate_document(seal(document))
        self.assertEqual(result["validation_status"], "fail")
        self.assertIn("DEDUP_KEY_COLLISION", {item["code"] for item in result["errors"]})

    def test_duplicate_attempt_identity_is_rejected(self):
        document = make_document()
        first = document["axes"][0]
        second = make_axis("SEC-03", "authorization-tenant-security")
        document["axes"].append(second)
        repeated = make_attempt(second, attempt_id="attempt-SEC-02")
        document["axis_results"].append(make_result(second, attempts=[repeated]))
        result = validator.validate_document(seal(document))
        self.assertEqual(result["validation_status"], "fail")
        self.assertIn("ATTEMPT_ID_COLLISION", {item["code"] for item in result["errors"]})

    def test_not_applicable_requires_hashed_evidence(self):
        axis = make_axis("DEP-01", "dependency-supply-chain-security", applicability="not-applicable")
        axis.pop("applicability_evidence")
        document = make_document()
        document["axes"] = [axis]
        document["axis_results"] = []
        document["declared_status"] = "partial"
        result = validator.validate_document(seal(document))
        self.assertEqual(result["validation_status"], "fail")
        self.assertIn("NA_EVIDENCE", {item["code"] for item in result["errors"]})

    def test_unknown_applicability_cannot_complete(self):
        document = make_document()
        document["axes"][0]["applicability"] = "unknown"
        document["axis_results"] = []
        result = validator.validate_document(seal(document))
        self.assertEqual(result["structural_outcome"], "blocked")
        self.assertIn("APPLICABILITY_UNKNOWN", {item["code"] for item in result["reasons"]})

    def test_schema_identifies_versioned_contract_and_required_fields(self):
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        self.assertEqual(schema["properties"]["contract"]["const"], "orchestration-evidence/v1")
        self.assertIn("axes", schema["required"])
        self.assertIn("axis_plan_sha256", schema["required"])

    def test_cli_exit_codes_distinguish_eligible_partial_and_invalid(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "evidence.json"
            document = make_document()
            path.write_text(json.dumps(document), encoding="utf-8")
            eligible = subprocess.run([sys.executable, str(SCRIPT), str(path)], capture_output=True, text=True)
            self.assertEqual(eligible.returncode, 0, eligible.stdout + eligible.stderr)
            document["axis_results"][0]["attempts"][0]["trace_evidence"] = None
            path.write_text(json.dumps(seal(document)), encoding="utf-8")
            partial = subprocess.run([sys.executable, str(SCRIPT), str(path)], capture_output=True, text=True)
            self.assertEqual(partial.returncode, 2, partial.stdout + partial.stderr)
            path.write_text("{", encoding="utf-8")
            invalid = subprocess.run([sys.executable, str(SCRIPT), str(path)], capture_output=True, text=True)
            self.assertEqual(invalid.returncode, 1, invalid.stdout + invalid.stderr)


if __name__ == "__main__":
    unittest.main()
