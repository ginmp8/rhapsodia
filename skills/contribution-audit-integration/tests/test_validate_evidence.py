from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "validate_evidence.py"
REPO = "owner/repo"
PARENT_ONE = "a" * 40
PARENT_TWO = "b" * 40
CONTRIBUTION = "c" * 40
SYNTHETIC_MERGE = "d" * 40
BASE_HEAD = "e" * 40
SOURCE_TIME = "2026-12-29T03:44:34Z"
EVENT_TIME = "2026-12-30T15:58:39Z"
CUTOFF_BEFORE = "2026-12-30T15:58:38Z"
CUTOFF_AT = "2026-12-30T15:58:39Z"
OBSERVED = "2026-12-30T16:05:00Z"
BUNDLE_SCHEMA = "contribution-audit-integration/evidence-bundle-v1"


class ValidateEvidenceTests(unittest.TestCase):
    def contribution(self, **overrides):
        row = {
            "repository": REPO,
            "sha": CONTRIBUTION,
            "source_time": SOURCE_TIME,
            "parents": [PARENT_ONE, PARENT_TWO],
            "baseline_sha": PARENT_ONE,
            "delta": "changed",
            "packet_id": "packet-1",
        }
        row.update(overrides)
        return row

    def integration_event(self, **overrides):
        row = {
            "id": f"github:{REPO}:pull_request:61:merged",
            "provider": "github",
            "repository": REPO,
            "kind": "integration",
            "event_time": EVENT_TIME,
            "coverage": "complete",
            "merged": True,
            "base_ref": "refs/heads/main",
            "base_sha": PARENT_ONE,
            "contribution_shas": [CONTRIBUTION],
            "integrated_sha": CONTRIBUTION,
            "synthetic_merge_sha": None,
        }
        row.update(overrides)
        return row

    def bundle(self, cutoff=CUTOFF_BEFORE, contributions=None, events=None, **extra):
        document = {
            "schema": BUNDLE_SCHEMA,
            "repository": REPO,
            "cutoff": cutoff,
            "observed_at": OBSERVED,
            "contributions": [self.contribution()] if contributions is None else contributions,
            "events": [self.integration_event()] if events is None else events,
        }
        document.update(extra)
        return document

    def run_bundle(self, document, *arguments):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bundle.json"
            path.write_text(json.dumps(document), encoding="utf-8")
            result = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "-S",
                    "-B",
                    str(SCRIPT),
                    "--input",
                    str(path),
                    *arguments,
                ],
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertTrue(result.stdout.strip(), result.stderr)
        return result.returncode, json.loads(result.stdout)

    def test_one_second_before_cutoff_excludes_only_integration_event(self):
        document = self.bundle(
            cutoff=CUTOFF_BEFORE,
            current_state={
                "base_ref": "refs/heads/main",
                "base_sha": BASE_HEAD,
                "contains_shas": [CONTRIBUTION],
            },
        )
        code, receipt = self.run_bundle(document)
        self.assertEqual(code, 0)
        self.assertEqual(receipt["status"], "ready")
        self.assertEqual(receipt["cutoff"], CUTOFF_BEFORE)
        self.assertEqual(receipt["events"][0]["event_time"], EVENT_TIME)
        self.assertEqual(receipt["events"][0]["disposition"], "excluded-by-cutoff")
        contribution = receipt["contributions"][0]
        self.assertEqual(contribution["source_time"], SOURCE_TIME)
        self.assertEqual(contribution["parents"], [PARENT_ONE, PARENT_TWO])
        self.assertEqual(contribution["baseline_sha"], PARENT_ONE)
        self.assertEqual(contribution["code"]["count"], 1)
        self.assertEqual(contribution["code"]["status"], "counted-at-or-before-cutoff")
        self.assertEqual(contribution["integration"]["status"], "excluded-by-cutoff")
        self.assertEqual(contribution["integration"]["count"], 0)
        self.assertEqual(contribution["integration"]["event_ids"], [])
        self.assertEqual(
            contribution["integration"]["excluded_future_event_ids"],
            [f"github:{REPO}:pull_request:61:merged"],
        )
        self.assertEqual(receipt["totals"]["code_contributions_counted"], 1)
        self.assertEqual(receipt["totals"]["integrated_contributions_counted"], 0)
        self.assertEqual(receipt["totals"]["integration_events_included"], 0)
        self.assertEqual(receipt["totals"]["events_excluded_by_cutoff"], 1)
        self.assertEqual(receipt["current_state"]["contains_shas"], [CONTRIBUTION])
        self.assertFalse(receipt["current_state"]["used_as_integration_evidence"])

    def test_one_second_at_cutoff_includes_once_without_double_counting(self):
        event = self.integration_event()
        document = self.bundle(
            cutoff=CUTOFF_AT,
            contributions=[self.contribution(), self.contribution(), self.contribution()],
            events=[event, dict(event), dict(event)],
        )
        code, receipt = self.run_bundle(document)
        self.assertEqual(code, 0)
        self.assertEqual(receipt["status"], "ready")
        self.assertEqual(len(receipt["contributions"]), 1)
        self.assertEqual(len(receipt["events"]), 1)
        contribution = receipt["contributions"][0]
        self.assertEqual(contribution["code"]["count"], 1)
        self.assertEqual(contribution["integration"]["status"], "integrated")
        self.assertEqual(contribution["integration"]["count"], 1)
        self.assertEqual(contribution["integration"]["event_ids"], [event["id"]])
        self.assertEqual(receipt["events"][0]["disposition"], "integration-included")
        self.assertEqual(receipt["totals"]["unique_code_contributions"], 1)
        self.assertEqual(receipt["totals"]["code_contributions_counted"], 1)
        self.assertEqual(receipt["totals"]["integrated_contributions_counted"], 1)
        self.assertEqual(receipt["totals"]["integration_events_included"], 1)
        self.assertEqual(receipt["totals"]["events_excluded_by_cutoff"], 0)

    def test_topic_head_publications_and_synthetic_merge_false_are_not_integration(self):
        events = []
        for index in range(3):
            events.append(
                {
                    "id": f"github:{REPO}:topic_head:{index}",
                    "provider": "github",
                    "repository": REPO,
                    "kind": "topic-head-publication",
                    "event_time": f"2026-12-30T12:0{index}:00Z",
                    "coverage": "complete",
                    "merged": False,
                    "base_ref": f"refs/heads/topic-{index}",
                    "base_sha": PARENT_ONE,
                    "contribution_shas": [CONTRIBUTION],
                    "integrated_sha": None,
                    "synthetic_merge_sha": None,
                }
            )
        events.append(
            {
                "id": f"github:{REPO}:pull_request:61:synthetic-merge",
                "provider": "github",
                "repository": REPO,
                "kind": "synthetic-pr-merge",
                "event_time": "2026-12-30T13:00:00Z",
                "coverage": "complete",
                "merged": False,
                "base_ref": "refs/heads/main",
                "base_sha": PARENT_ONE,
                "contribution_shas": [CONTRIBUTION],
                "integrated_sha": None,
                "synthetic_merge_sha": SYNTHETIC_MERGE,
            }
        )
        document = self.bundle(cutoff=CUTOFF_AT, events=events)
        code, receipt = self.run_bundle(document)
        self.assertEqual(code, 2)
        self.assertEqual(receipt["status"], "unknown")
        self.assertEqual(
            [event["disposition"] for event in receipt["events"]],
            ["not-integration"] * 4,
        )
        contribution = receipt["contributions"][0]
        self.assertEqual(contribution["code"]["count"], 1)
        self.assertEqual(contribution["integration"]["status"], "unknown")
        self.assertEqual(contribution["integration"]["count"], 0)
        self.assertEqual(
            contribution["integration"]["reason"], "only-non-integration-evidence"
        )
        self.assertEqual(len(contribution["integration"]["non_integration_event_ids"]), 4)
        self.assertEqual(receipt["totals"]["integration_events_included"], 0)
        self.assertEqual(receipt["totals"]["events_not_integration"], 4)

    def test_missing_event_and_required_worker_are_explicit_unknown(self):
        document = self.bundle(cutoff=CUTOFF_AT, events=[])
        code, receipt = self.run_bundle(document)
        self.assertEqual(code, 2)
        self.assertEqual(receipt["status"], "unknown")
        self.assertEqual(receipt["worker_receipt"]["state"], "not-required")
        contribution = receipt["contributions"][0]
        self.assertEqual(contribution["code"]["count"], 1)
        self.assertEqual(contribution["integration"]["status"], "unknown")
        self.assertEqual(
            contribution["integration"]["reason"], "no-provider-integration-evidence"
        )
        self.assertEqual(contribution["integration"]["count"], 0)
        code, receipt = self.run_bundle(document, "--require-worker")
        self.assertEqual(code, 2)
        self.assertEqual(
            receipt["worker_receipt"],
            {"state": "unknown", "reason": "missing-worker-receipt"},
        )

    def test_completed_worker_receipt_satisfies_required_worker(self):
        document = self.bundle(cutoff=CUTOFF_AT)
        payload = {key: value for key, value in document.items() if key != "worker"}
        digest = hashlib.sha256(
            json.dumps(
                payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True
            ).encode("utf-8")
        ).hexdigest()
        document["worker"] = {
            "worker_id": "worker-1",
            "invocation_id": "invocation-1",
            "status": "completed",
            "input_sha256": digest,
        }
        code, receipt = self.run_bundle(document, "--require-worker")
        self.assertEqual(code, 0)
        self.assertEqual(receipt["status"], "ready")
        self.assertEqual(receipt["worker_receipt"]["state"], "recorded")
        self.assertEqual(receipt["worker_receipt"]["worker_id"], "worker-1")
        self.assertEqual(receipt["worker_receipt"]["input_sha256"], digest)

    def test_contradictory_duplicate_events_and_objects_fail_closed(self):
        event = self.integration_event()
        conflicting_event = dict(event, event_time="2026-12-30T15:58:40Z")
        document = self.bundle(cutoff=CUTOFF_AT, events=[event, conflicting_event])
        code, receipt = self.run_bundle(document)
        self.assertEqual(code, 2)
        self.assertEqual(receipt["status"], "conflicting")
        self.assertIn("event_time", receipt["error"])
        conflicting_object = self.contribution(source_time="2026-12-29T03:44:35Z")
        document = self.bundle(
            cutoff=CUTOFF_AT,
            contributions=[self.contribution(), conflicting_object],
        )
        code, receipt = self.run_bundle(document)
        self.assertEqual(code, 2)
        self.assertEqual(receipt["status"], "conflicting")
        self.assertIn("source_time", receipt["error"])

    def test_worker_digest_mismatch_and_incomplete_reports_fail_closed(self):
        document = self.bundle(cutoff=CUTOFF_AT)
        document["worker"] = {
            "worker_id": "worker-1",
            "invocation_id": "invocation-1",
            "status": "completed",
            "input_sha256": "0" * 64,
        }
        code, receipt = self.run_bundle(document, "--require-worker")
        self.assertEqual(code, 2)
        self.assertEqual(receipt["status"], "conflicting")
        document = self.bundle(cutoff=CUTOFF_AT)
        document["worker"] = {
            "worker_id": "worker-1",
            "invocation_id": "invocation-1",
            "status": "running",
        }
        code, receipt = self.run_bundle(document, "--require-worker")
        self.assertEqual(code, 2)
        self.assertEqual(receipt["status"], "unknown")
        self.assertEqual(receipt["worker_receipt"]["reason"], "worker-receipt-not-completed")

    def test_whitespace_candidate_is_not_semantic_proof(self):
        document = self.bundle(
            cutoff=CUTOFF_AT,
            contributions=[self.contribution(delta="whitespace-candidate")],
        )
        code, receipt = self.run_bundle(document)
        self.assertEqual(code, 0)
        delta = receipt["contributions"][0]["delta"]
        self.assertEqual(delta["class"], "whitespace-candidate")
        self.assertFalse(delta["semantic_proof"])

    def test_incomplete_provider_evidence_is_explicit_unknown_not_integrated(self):
        partial = self.integration_event(coverage="partial")
        document = self.bundle(cutoff=CUTOFF_AT, events=[partial])
        code, receipt = self.run_bundle(document)
        self.assertEqual(code, 2)
        self.assertEqual(receipt["status"], "unknown")
        self.assertEqual(receipt["events"][0]["disposition"], "unknown")
        self.assertEqual(receipt["events"][0]["reason"], "incomplete-provider-evidence")
        contribution = receipt["contributions"][0]
        self.assertEqual(contribution["integration"]["status"], "unknown")
        self.assertEqual(contribution["integration"]["count"], 0)

    def test_missing_pinned_integration_evidence_is_explicit_unknown(self):
        event = self.integration_event(base_sha=None, integrated_sha=None)
        document = self.bundle(cutoff=CUTOFF_AT, events=[event])
        code, receipt = self.run_bundle(document)
        self.assertEqual(code, 2)
        self.assertEqual(receipt["status"], "unknown")
        self.assertEqual(receipt["events"][0]["disposition"], "unknown")
        self.assertIn("missing-pinned-evidence", receipt["events"][0]["reason"])

    def test_commit_name_and_deployment_fields_are_rejected(self):
        contribution = self.contribution()
        contribution["commit_message"] = "grade A from commit name"
        document = self.bundle(cutoff=CUTOFF_AT, contributions=[contribution])
        code, receipt = self.run_bundle(document)
        self.assertEqual(code, 2)
        self.assertEqual(receipt["status"], "invalid")
        self.assertIn("unsupported fields", receipt["error"])

    def test_naive_timestamp_is_invalid(self):
        document = self.bundle(cutoff="2026-12-30T15:58:38")
        code, receipt = self.run_bundle(document)
        self.assertEqual(code, 2)
        self.assertEqual(receipt["status"], "invalid")
        self.assertIn("cutoff", receipt["error"])

    def test_provider_event_after_observation_is_invalid(self):
        document = self.bundle(cutoff=CUTOFF_AT)
        document["observed_at"] = "2026-12-30T15:58:38Z"
        code, receipt = self.run_bundle(document)
        self.assertEqual(code, 2)
        self.assertEqual(receipt["status"], "invalid")
        self.assertIn("observed_at", receipt["error"])

    def test_required_completed_worker_needs_input_digest(self):
        document = self.bundle(cutoff=CUTOFF_AT)
        document["worker"] = {
            "worker_id": "worker-1",
            "invocation_id": "invocation-1",
            "status": "completed",
        }
        code, receipt = self.run_bundle(document, "--require-worker")
        self.assertEqual(code, 2)
        self.assertEqual(receipt["status"], "unknown")
        self.assertEqual(receipt["worker_receipt"]["state"], "unknown")
        self.assertEqual(
            receipt["worker_receipt"]["reason"], "missing-worker-input-sha256"
        )
        code, receipt = self.run_bundle(document)
        self.assertEqual(code, 0)
        self.assertEqual(receipt["status"], "ready")
        self.assertEqual(receipt["worker_receipt"]["state"], "recorded")
        self.assertNotIn("input_sha256", receipt["worker_receipt"])

    def test_partial_coverage_after_cutoff_is_unknown_not_excluded(self):
        partial = self.integration_event(coverage="partial")
        document = self.bundle(cutoff=CUTOFF_BEFORE, events=[partial])
        code, receipt = self.run_bundle(document)
        self.assertEqual(code, 2)
        self.assertEqual(receipt["status"], "unknown")
        event = receipt["events"][0]
        self.assertEqual(event["disposition"], "unknown")
        self.assertEqual(event["reason"], "incomplete-provider-evidence")
        contribution = receipt["contributions"][0]
        self.assertEqual(contribution["code"]["count"], 1)
        self.assertEqual(contribution["code"]["status"], "counted-at-or-before-cutoff")
        self.assertEqual(contribution["integration"]["status"], "unknown")
        self.assertEqual(contribution["integration"]["count"], 0)
        self.assertEqual(contribution["integration"]["excluded_future_event_ids"], [])
        self.assertEqual(
            contribution["integration"]["unknown_event_ids"], [partial["id"]]
        )
        self.assertEqual(receipt["totals"]["events_excluded_by_cutoff"], 0)
        self.assertEqual(receipt["totals"]["events_unknown"], 1)


if __name__ == "__main__":
    unittest.main()
