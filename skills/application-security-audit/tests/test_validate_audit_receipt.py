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
SPEC = importlib.util.spec_from_file_location("validate_audit_receipt", ROOT / "scripts/validate_audit_receipt.py")
validator = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(validator)
OWNERS = validator.load_owner_map()
NA_SCENARIO = "SEC-08"
EXPECTED_OWNERS = {
    "SEC-01": "secure-code-review",
    "SEC-02": "authentication-session-security",
    "SEC-03": "authorization-tenant-security",
    "SEC-04": "web-input-output-security",
    "SEC-05": "api-resource-security",
    "SEC-06": "browser-boundary-security",
    "SEC-07": "deployment-exposure-security",
    "SEC-08": "dependency-supply-chain-security",
    "SEC-09": "database-credential-security",
}


def seal(record: dict) -> dict:
    record["result_sha256"] = validator.digest(record["result"])
    record.pop("receipt_sha256", None)
    record["receipt_sha256"] = validator.digest(record)
    return record


def make_receipt() -> dict:
    identity = {"kind": "git", "revision": "a" * 40, "content_sha256": "b" * 64}
    plan = []
    workers = []
    for index, (scenario_id, owner) in enumerate(OWNERS.items(), start=1):
        if scenario_id == NA_SCENARIO:
            plan.append({"scenario_id": scenario_id, "owner_skill": owner, "applicability": "not-applicable",
                         "rationale": "The pinned source contains no dependency manifest or lockfile.",
                         "evidence_refs": [{"ref": "tree:dependency-manifest-inventory", "sha256": "1" * 64}]})
            continue
        plan.append({"scenario_id": scenario_id, "owner_skill": owner, "applicability": "applicable",
                     "rationale": "Relevant web application source and configuration are in the pinned tree.",
                     "evidence_refs": []})
        workers.append(seal({
            "scenario_id": scenario_id,
            "owner_skill": owner,
            "worker_id": f"worker-{scenario_id}",
            "session_id": f"session-{scenario_id}",
            "source_identity": copy.deepcopy(identity),
            "context_receipt": {"isolation": "fresh-context", "budget_bytes": 12000,
                                "ref": f"context-receipt:{scenario_id}", "sha256": f"{index + 100:064x}"},
            "status": "complete",
            "result": {
                "reviewed_surfaces": [f"{scenario_id.lower()} source and existing tests"],
                "evidence_refs": [{"ref": f"source:{scenario_id}:reviewed", "sha256": f"{index:064x}"}],
                "finding_refs": [f"{scenario_id}-F1"] if scenario_id == "SEC-03" else [],
            },
            "host_trace": {"ref": f"host-trace:{scenario_id}", "sha256": f"{index + 30:064x}"},
        }))

    reviewer_result = {
        "reviewed_surfaces": ["all dispatched security domains and cross-domain paths"],
        "evidence_refs": [{"ref": "review:worker-receipt-set", "sha256": "9" * 64}],
        "finding_refs": ["REVIEW-F1"],
    }
    review = seal({
        "role": "independent-cross-domain-verifier",
        "owner_skill": "bug-security-hunter",
        "worker_id": "worker-independent-review",
        "session_id": "session-independent-review",
        "source_identity": copy.deepcopy(identity),
        "context_receipt": {"isolation": "fresh-context", "budget_bytes": 12000,
                            "ref": "context-receipt:independent-review", "sha256": "d" * 64},
        "status": "complete",
        "covered_scenario_ids": sorted(row["scenario_id"] for row in workers),
        "reviewed_worker_receipt_sha256": sorted(row["receipt_sha256"] for row in workers),
        "reviewed_host_trace_refs": sorted(row["host_trace"]["ref"] for row in workers),
        "result": reviewer_result,
        "host_trace": {"ref": "host-trace:independent-review", "sha256": "a" * 64},
    })
    return {
        "schema": validator.SCHEMA,
        "audit_id": "audit-synthetic-001",
        "mode": "full-audit",
        "execution_mode": "host-workers",
        "claimed_status": "complete",
        "source_identity": identity,
        "workflow_plan": {"contract": "dynamic-workflow-plan/v1", "ref": "host-plan:audit-synthetic-001",
                          "sha256": "e" * 64, "budgets": {"max_workers": 9, "max_parallel": 4,
                          "max_total_agents": 10, "max_rounds": 1, "max_retries_per_unit": 0}},
        "scenario_plan": plan,
        "worker_receipts": workers,
        "independent_review": review,
        "synthesis": {"status": "complete", "finding_groups": [
            {"finding_id": "AS-F-001", "dedupe_key": "dedupe-authz-1", "source_refs": ["SEC-03/SEC-03-F1"], "disposition": "finding"},
            {"finding_id": "AS-F-002", "dedupe_key": "dedupe-review-1", "source_refs": ["independent-review/REVIEW-F1"], "disposition": "finding"},
        ]},
    }


def rehash_receipts(document: dict) -> None:
    for receipt in document["worker_receipts"]:
        seal(receipt)
    review = document.get("independent_review")
    if isinstance(review, dict):
        review["reviewed_worker_receipt_sha256"] = sorted(row["receipt_sha256"] for row in document["worker_receipts"])
        review["reviewed_host_trace_refs"] = sorted(row["host_trace"]["ref"] for row in document["worker_receipts"])
        seal(review)


class AuditReceiptTests(unittest.TestCase):
    def test_valid_receipt_is_only_structurally_complete_eligible(self):
        result = validator.validate_receipt(make_receipt(), OWNERS)
        self.assertEqual(result["validation_status"], "pass", result["errors"])
        self.assertEqual(result["structural_outcome"], "complete-eligible")
        self.assertEqual(result["scenario_count"], 9)
        self.assertEqual(result["host_trace_authenticity"], "not-verified-by-this-structural-validator")

    def test_missing_worker_turns_claimed_complete_into_rejection(self):
        document = make_receipt()
        document["worker_receipts"].pop()
        rehash_receipts(document)
        result = validator.validate_receipt(document, OWNERS)
        self.assertEqual(result["validation_status"], "fail")
        self.assertIn("FALSE_COMPLETE", {row["code"] for row in result["errors"]})

    def test_missing_worker_may_be_reported_as_partial(self):
        document = make_receipt()
        missing = document["worker_receipts"].pop()
        document["claimed_status"] = "partial"
        document["independent_review"]["covered_scenario_ids"].remove(missing["scenario_id"])
        rehash_receipts(document)
        result = validator.validate_receipt(document, OWNERS)
        self.assertEqual(result["validation_status"], "pass", result["errors"])
        self.assertEqual(result["structural_outcome"], "partial")
        self.assertTrue(any("missing worker receipt" in reason for reason in result["reasons"]))

    def test_duplicate_worker_or_session_is_rejected(self):
        document = make_receipt()
        document["worker_receipts"][1]["session_id"] = document["worker_receipts"][0]["session_id"]
        rehash_receipts(document)
        result = validator.validate_receipt(document, OWNERS)
        self.assertIn("DUPLICATE_WORKER_SESSION", {row["code"] for row in result["errors"]})

    def test_mismatched_source_identity_is_rejected(self):
        document = make_receipt()
        document["worker_receipts"][0]["source_identity"]["revision"] = "c" * 40
        rehash_receipts(document)
        result = validator.validate_receipt(document, OWNERS)
        self.assertIn("SOURCE_IDENTITY_MISMATCH", {row["code"] for row in result["errors"]})

    def test_plan_only_or_checklist_only_cannot_claim_complete(self):
        for execution_mode in ("plan-only", "checklist-only"):
            with self.subTest(execution_mode=execution_mode):
                document = make_receipt()
                document["execution_mode"] = execution_mode
                document["worker_receipts"] = []
                document["independent_review"] = None
                document["claimed_status"] = "complete"
                result = validator.validate_receipt(document, OWNERS)
                self.assertEqual(result["validation_status"], "fail")
                self.assertEqual(result["structural_outcome"], "blocked")
                self.assertIn("FALSE_COMPLETE", {row["code"] for row in result["errors"]})

    def test_workers_without_independent_review_are_partial(self):
        document = make_receipt()
        document["claimed_status"] = "partial"
        document["independent_review"] = None
        document["synthesis"] = {"status": "partial", "finding_groups": [
            {"finding_id": "AS-F-001", "dedupe_key": "dedupe-authz-1", "source_refs": ["SEC-03/SEC-03-F1"], "disposition": "finding"},
        ]}
        result = validator.validate_receipt(document, OWNERS)
        self.assertEqual(result["validation_status"], "pass", result["errors"])
        self.assertEqual(result["structural_outcome"], "partial")

    def test_not_applicable_requires_hashed_evidence(self):
        document = make_receipt()
        row = next(item for item in document["scenario_plan"] if item["scenario_id"] == NA_SCENARIO)
        row["evidence_refs"] = []
        result = validator.validate_receipt(document, OWNERS)
        self.assertEqual(result["validation_status"], "fail")
        self.assertIn("NA_EVIDENCE_MISSING", {item["code"] for item in result["errors"]})

    def test_unknown_applicability_prevents_complete(self):
        document = make_receipt()
        row = next(item for item in document["scenario_plan"] if item["scenario_id"] == NA_SCENARIO)
        row["applicability"] = "unknown"
        row["evidence_refs"] = []
        document["claimed_status"] = "partial"
        result = validator.validate_receipt(document, OWNERS)
        self.assertEqual(result["validation_status"], "pass", result["errors"])
        self.assertEqual(result["structural_outcome"], "partial")
        self.assertEqual(result["unknown_scenarios"], 1)

    def test_duplicate_synthesized_findings_and_dedupe_keys_are_rejected(self):
        document = make_receipt()
        document["synthesis"]["finding_groups"].append(copy.deepcopy(document["synthesis"]["finding_groups"][0]))
        result = validator.validate_receipt(document, OWNERS)
        self.assertIn("DUPLICATE_FINDING", {row["code"] for row in result["errors"]})
        self.assertIn("DUPLICATE_FINDING_SOURCE", {row["code"] for row in result["errors"]})

    def test_result_digest_mismatch_is_rejected(self):
        document = make_receipt()
        document["worker_receipts"][0]["result"]["reviewed_surfaces"].append("changed after sealing")
        result = validator.validate_receipt(document, OWNERS)
        self.assertIn("RESULT_DIGEST_MISMATCH", {row["code"] for row in result["errors"]})

    def test_plan_budget_must_cover_workers_and_independent_review(self):
        document = make_receipt()
        document["workflow_plan"]["budgets"]["max_workers"] = 8
        result = validator.validate_receipt(document, OWNERS)
        self.assertIn("WORKFLOW_BUDGET", {row["code"] for row in result["errors"]})

    def test_fresh_bounded_context_is_required_for_each_receipt(self):
        document = make_receipt()
        document["worker_receipts"][0]["context_receipt"]["budget_bytes"] = 0
        rehash_receipts(document)
        result = validator.validate_receipt(document, OWNERS)
        self.assertIn("FRESH_CONTEXT_MISSING", {row["code"] for row in result["errors"]})

    def test_receipt_digest_mismatch_is_rejected(self):
        document = make_receipt()
        document["worker_receipts"][0]["receipt_sha256"] = "f" * 64
        result = validator.validate_receipt(document, OWNERS)
        self.assertIn("RECEIPT_DIGEST_MISMATCH", {row["code"] for row in result["errors"]})

    def test_cli_exit_codes_separate_complete_eligible_and_partial(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "receipt.json"
            command = [sys.executable, "-I", "-S", "-B", str(ROOT / "scripts/validate_audit_receipt.py"), str(path)]
            path.write_text(json.dumps(make_receipt()), encoding="utf-8")
            complete = subprocess.run(command, capture_output=True, text=True, check=False)
            self.assertEqual(complete.returncode, 0, complete.stdout + complete.stderr)
            self.assertEqual(json.loads(complete.stdout)["structural_outcome"], "complete-eligible")

            document = make_receipt()
            document["claimed_status"] = "partial"
            missing = document["worker_receipts"].pop()
            document["independent_review"]["covered_scenario_ids"].remove(missing["scenario_id"])
            rehash_receipts(document)
            path.write_text(json.dumps(document), encoding="utf-8")
            partial = subprocess.run(command, capture_output=True, text=True, check=False)
            self.assertEqual(partial.returncode, 2, partial.stdout + partial.stderr)
            self.assertEqual(json.loads(partial.stdout)["structural_outcome"], "partial")

    def test_activation_and_route_fixtures_cover_owner_boundaries(self):
        activation = json.loads((ROOT / "evals/activation-scenarios.json").read_text(encoding="utf-8"))
        groups = {row["group"] for row in activation["scenarios"]}
        self.assertEqual(groups, {"activation", "non-activation", "ambiguous", "boundary", "adversarial", "holdout"})
        routes = json.loads((ROOT / "evals/routing-cases.json").read_text(encoding="utf-8"))["cases"]
        direct = [row for row in routes if row["route"] == "direct-specialist"]
        direct_scenarios = {row["scenario_ids"][0] for row in direct}
        broad = next(row for row in routes if row["id"] == "full-web-audit")
        self.assertEqual(direct_scenarios, {"SEC-01", "SEC-02", "SEC-09"})
        self.assertTrue(all(len(row["scenario_ids"]) == 1 for row in direct))
        self.assertTrue(all(not row["worker_required"] for row in direct))
        self.assertTrue(all(not row["reviewer_required"] for row in direct))
        self.assertEqual(broad["scenario_ids"], list(OWNERS))
        self.assertTrue(broad["worker_required"])
        self.assertTrue(broad["reviewer_required"])
        self.assertEqual(OWNERS["SEC-01"], "secure-code-review")
        self.assertEqual(OWNERS["SEC-03"], "authorization-tenant-security")
        self.assertEqual(OWNERS, EXPECTED_OWNERS)


    def test_cross_domain_source_evidence_cases_name_missing_proofs(self):
        payload = json.loads((ROOT / "evals/source-evidence-cases.json").read_text(encoding="utf-8"))
        self.assertEqual(payload["evidence_status"], "planned-not-executed")
        self.assertEqual({case["id"] for case in payload["cases"]}, {
            "spa-200-is-not-file-evidence",
            "rls-is-not-complete-application-authorization",
            "provenance-signature-is-not-dependency-safety",
        })
        self.assertTrue(all(case["missing_evidence"] and case["expected_review"] for case in payload["cases"]))


if __name__ == "__main__":
    unittest.main()
