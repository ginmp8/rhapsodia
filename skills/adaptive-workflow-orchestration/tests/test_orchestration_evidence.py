from __future__ import annotations

import copy
import hashlib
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
        "adapter_ref": None,
        "adapter_status": adapter_status if native_route else "not-applicable",
        "trace_evidence": {} if trace else None,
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


def seal(document: dict, host: str = "codex") -> dict:
    """Build synthetic evidence before applying any replay or tampering mutations."""
    document["axis_plan_sha256"] = validator.digest(document["axes"])
    pin = {
        "host_id": host,
        "adapter_ref": f"adapter:{host}/v1",
        "capability_ref": f"capability:{host}/v1",
        "capability_sha256": hashlib.sha256(host.encode()).hexdigest(),
    }
    payload = {**pin, "workflow_plan_sha256": document["workflow_plan"]["sha256"],
               "axis_plan_sha256": document["axis_plan_sha256"]}
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    cell = {"host_id": host, "binding_sha256": hashlib.sha256(encoded).hexdigest()}
    document["host_binding"] = {**pin, **cell}
    inputs = {axis["axis_id"]: axis.get("input_sha256") for axis in document["axes"]}
    for row in document["axis_results"]:
        for attempt in row["attempts"]:
            attempt.update(cell)
            if attempt["route"] == "native-worker":
                attempt["adapter_ref"] = pin["adapter_ref"]
            if attempt["trace_evidence"] is not None:
                observed = {**cell, "attempt_id": attempt["attempt_id"],
                            "input_sha256": inputs[row["axis_id"]],
                            "native_executor_identity": attempt["native_executor_identity"],
                            "output_sha256": attempt["output_sha256"]}
                attempt["trace_evidence"] = {
                    **observed, "ref": f"trace:{host}:{attempt['attempt_id']}",
                    "sha256": validator.digest({"model": "same-model", **observed}),
                }
    return document


def make_document(host: str = "codex") -> dict:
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
    }, host)


def two_required_axes() -> dict:
    document = make_document()
    second = make_axis("SEC-03", "authorization-tenant-security")
    document["axes"].append(second)
    document["axis_results"].append(make_result(second))
    return seal(document)


class OrchestrationEvidenceTests(unittest.TestCase):
    def assert_invalid(self, document, code):
        result = validator.validate_document(document)
        self.assertEqual(result["structural_outcome"], "invalid", result)
        self.assertEqual(result["validation_status"], "fail")
        self.assertIn(code, {error["code"] for error in result["errors"]})
        self.assertFalse(result["complete_eligible"])
        self.assertFalse(result["host_execution_verified"])

    def test_adapter_swap_with_unchanged_plan_and_trace_is_invalid(self):
        document = make_document()
        document["axis_results"][0]["attempts"][0]["adapter_ref"] = "adapter:copilot/v1"
        self.assert_invalid(document, "ATTEMPT_BINDING_MISMATCH")

    def test_host_cells_share_neutral_axes_and_reject_trace_replay(self):
        primary, secondary = make_document("codex"), make_document("copilot")
        for document in (primary, secondary):
            self.assertTrue(validator.validate_document(document)["complete_eligible"])
        self.assertEqual(primary["axes"], secondary["axes"])
        self.assertEqual(primary["axis_plan_sha256"], secondary["axis_plan_sha256"])
        self.assertNotEqual(primary["host_binding"]["binding_sha256"],
                            secondary["host_binding"]["binding_sha256"])
        source = primary["axis_results"][0]["attempts"][0]
        target = secondary["axis_results"][0]["attempts"][0]
        self.assertNotEqual(source["trace_evidence"]["sha256"], target["trace_evidence"]["sha256"])
        target["trace_evidence"] = copy.deepcopy(source["trace_evidence"])
        self.assert_invalid(secondary, "TRACE_BINDING_MISMATCH")

    def test_planned_cell_needs_every_pin_and_binds_both_plan_digests(self):
        planned = make_document()
        planned.update(declared_status="planned", axis_results=[])
        for field in [None, *planned["host_binding"]]:
            with self.subTest(missing=field):
                document = copy.deepcopy(planned)
                if field is None:
                    del document["host_binding"]
                else:
                    del document["host_binding"][field]
                self.assert_invalid(document, "FIELD_MISSING")
        for field in planned["host_binding"]:
            with self.subTest(changed=field):
                document = copy.deepcopy(planned)
                document["host_binding"][field] = "0" * 64 if field.endswith("sha256") else "changed"
                self.assert_invalid(document, "HOST_BINDING_MISMATCH")
        document = copy.deepcopy(planned)
        document["workflow_plan"]["sha256"] = "2" * 64
        self.assert_invalid(document, "HOST_BINDING_MISMATCH")
        planned["axes"][0]["applicability_rationale"] = "Changed after dispatch"
        planned["axis_plan_sha256"] = validator.digest(planned["axes"])
        self.assert_invalid(planned, "HOST_BINDING_MISMATCH")

    def test_attempt_and_trace_bindings_are_checked_independently(self):
        for field in ("host_id", "binding_sha256"):
            with self.subTest(attempt=field):
                document = make_document()
                document["axis_results"][0]["attempts"][0][field] = "0" * 64
                self.assert_invalid(document, "ATTEMPT_BINDING_MISMATCH")
        for field in ("host_id", "binding_sha256", "attempt_id", "input_sha256",
                      "native_executor_identity", "output_sha256"):
            with self.subTest(trace=field):
                document = make_document()
                document["axis_results"][0]["attempts"][0]["trace_evidence"][field] = "0" * 64
                self.assert_invalid(document, "TRACE_BINDING_MISMATCH")

    def test_malformed_pins_and_legacy_unbound_trace_are_invalid(self):
        for field in ("host_id", "adapter_ref", "capability_ref"):
            with self.subTest(field=field):
                document = make_document()
                document["host_binding"][field] = " "
                self.assert_invalid(document, "HOST_BINDING_REF")
        for field in ("capability_sha256", "binding_sha256"):
            with self.subTest(field=field):
                document = make_document()
                document["host_binding"][field] = "A" * 64
                self.assert_invalid(document, "HOST_BINDING_DIGEST")
        document = make_document()
        document["axis_results"][0]["attempts"][0]["trace_evidence"] = {"ref": "trace:old", "sha256": "d" * 64}
        self.assert_invalid(document, "TRACE_SHAPE")

    def test_distinct_native_sessions_on_same_model_need_unique_trace_hashes(self):
        document = two_required_axes()
        first, second = [row["attempts"][0] for row in document["axis_results"]]
        self.assertNotEqual(first["native_executor_identity"], second["native_executor_identity"])
        self.assertTrue(validator.validate_document(document)["complete_eligible"])
        second["trace_evidence"]["sha256"] = first["trace_evidence"]["sha256"]
        self.assert_invalid(document, "TRACE_DIGEST_COLLISION")

    def test_planned_required_axis_must_declare_distinct_executor(self):
        document = make_document()
        document.update(declared_status="planned", axis_results=[])
        document["axes"][0]["executor_separation"] = "same-executor-allowed"
        self.assert_invalid(seal(document), "REQUIRED_EXECUTOR_SEPARATION")

    def test_required_axes_cannot_opt_into_sharing_an_executor(self):
        document = make_document()
        first = document["axes"][0]
        first["executor_separation"] = "same-executor-allowed"
        second = make_axis("SEC-03", "authorization-tenant-security", separation="same-executor-allowed")
        document["axes"].append(second)
        document["axis_results"].append(make_result(second, attempts=[
            make_attempt(second, attempt_id="second", executor_id=f"native-session-{first['axis_id']}")]))
        self.assert_invalid(seal(document), "REQUIRED_EXECUTOR_SEPARATION")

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
        self.assert_invalid(seal(document), "EXECUTOR_IDENTITY_COLLISION")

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
        first = make_axis("OPTIONAL-0", "web-input-output-security", mode="OPTIONAL",
                          separation="same-executor-allowed")
        document["axes"].append(first)
        document["axis_results"].append(make_result(first))
        optional = make_axis("OPTIONAL-1", "web-input-output-security", mode="OPTIONAL",
                             fallback="none", separation="same-executor-allowed")
        document["axes"].append(optional)
        document["axis_results"].append(make_result(
            optional, attempts=[make_attempt(optional, attempt_id="optional-reuse",
                                             executor_id=f"native-session-{first['axis_id']}")]))
        result = validator.validate_document(seal(document))
        self.assertEqual(result["structural_outcome"], "complete-eligible")

    def test_retry_keeps_logical_and_dedup_identity_but_changes_attempt_id(self):
        document = make_document()
        axis = document["axes"][0]
        first = make_attempt(axis, attempt_id="attempt-1", attempt_number=1, output_status="partial")
        second = make_attempt(axis, attempt_id="attempt-2", attempt_number=2)
        document["axis_results"] = [make_result(axis, attempts=[first, second])]
        result = validator.validate_document(seal(document))
        self.assertEqual(result["structural_outcome"], "complete-eligible")
        self.assertEqual(first["logical_task_id"], second["logical_task_id"])
        self.assertEqual(first["dedup_key_sha256"], second["dedup_key_sha256"])
        self.assertNotEqual(first["attempt_id"], second["attempt_id"])
        self.assertEqual(first["native_executor_identity"], second["native_executor_identity"])
        self.assertNotEqual(first["trace_evidence"]["sha256"], second["trace_evidence"]["sha256"])
        second["trace_evidence"]["sha256"] = first["trace_evidence"]["sha256"]
        self.assert_invalid(document, "TRACE_DIGEST_COLLISION")
        first["trace_evidence"] = None
        result = validator.validate_document(seal(document))
        self.assertEqual(result["structural_outcome"], "partial")
        self.assertIn("TRACE_MISSING", {item["code"] for item in result["reasons"]})

    def test_successful_retry_cannot_hide_previous_cross_axis_executor_reuse(self):
        document = two_required_axes()
        axis = document["axes"][0]
        shared = document["axis_results"][1]["attempts"][0]["native_executor_identity"]
        document["axis_results"][0]["attempts"] = [
            make_attempt(axis, attempt_id="first", executor_id=shared, output_status="failed"),
            make_attempt(axis, attempt_id="retry", attempt_number=2),
        ]
        self.assert_invalid(seal(document), "EXECUTOR_IDENTITY_COLLISION")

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
        self.assertIn("host_binding", schema["required"])
        self.assertEqual(set(schema["properties"]["host_binding"]["required"]),
                         set(make_document()["host_binding"]))
        for key in ("host_id", "binding_sha256"):
            self.assertIn(key, schema["$defs"]["attempt"]["required"])
        trace = make_document()["axis_results"][0]["attempts"][0]["trace_evidence"]
        self.assertEqual(set(schema["$defs"]["traceEvidence"]["oneOf"][0]["required"]), set(trace))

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
