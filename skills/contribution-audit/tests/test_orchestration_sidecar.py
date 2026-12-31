"""Synthetic structural cases only. No host execution or worker receipts."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SKILLS = Path(__file__).resolve().parents[2]
VALIDATOR = SKILLS / "adaptive-workflow-orchestration/scripts/validate_orchestration_evidence.py"


def digest(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def fixture(host):
    plan = dict(contract="dynamic-workflow-plan/v1", ref="plan:test", sha256="a" * 64)
    axes = []
    for name in ("integration", "delivery"):
        key = dict(skill="contribution-audit-" + name, input_sha256=digest(name),
                   scope=dict(repository="test/café", skill_version="0.1.0"))
        axes.append(dict(**key, axis_id=name, logical_task_id="task-" + name,
                         dedup_key_sha256=digest(key), mode="REQUIRED", applicability="applicable",
                         applicability_rationale="Check merge and build for the same revision",
                         executor_separation="distinct-native-executor", fallback_policy="none"))
    pin = dict(host_id=host, adapter_ref=host + "/v1", capability_ref=host + "/snapshot",
               capability_sha256=digest(host))
    pin["binding_sha256"] = digest(dict(**pin, workflow_plan_sha256=plan["sha256"],
                                        axis_plan_sha256=digest(axes)))
    rows = []
    for axis in axes:
        name = axis["axis_id"]
        task = axis["logical_task_id"]
        observed = dict(host_id=host, binding_sha256=pin["binding_sha256"], attempt_id=host + name,
                        native_executor_identity=host + "/" + name, output_sha256=digest(task))
        trace = dict(**observed, input_sha256=axis["input_sha256"], ref="test/" + host + name,
                     sha256=digest(observed))
        attempt = dict(**observed, trace_evidence=trace, logical_task_id=task, attempt_number=1,
                       dedup_key_sha256=axis["dedup_key_sha256"], route="native-worker",
                       adapter_ref=pin["adapter_ref"], adapter_status="recognized", output_status="complete")
        rows.append(dict(axis_id=name, logical_task_id=task, status="complete", attempts=[attempt]))
    return dict(contract="orchestration-evidence/v1", workflow_plan=plan, axes=axes,
                domain_ledger=dict(owner_skill="contribution-audit", ref="ledger:test"),
                axis_plan_sha256=digest(axes), host_binding=pin, axis_results=rows, declared_status="complete")


@unittest.skipUnless(VALIDATOR.is_file(), "N/D until the shared validator is integrated")
class ParentSidecar(unittest.TestCase):
    def check(self, document, code, outcome, error=None):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "case.json"
            path.write_text(json.dumps(document), encoding="utf-8")
            result = subprocess.run([sys.executable, "-I", "-S", "-B", VALIDATOR, path],
                                    capture_output=True, cwd=folder)
        self.assertEqual(result.returncode, code, (result.stdout, result.stderr))
        receipt = json.loads(result.stdout)
        self.assertEqual(receipt["structural_outcome"], outcome, receipt)
        self.assertIs(receipt["host_execution_verified"], False)
        if error:
            self.assertEqual({item["code"] for item in receipt["errors"]}, {error})

    def test_host_changes_preserve_work(self):
        first, second = fixture("A"), fixture("B")
        self.assertEqual(first["axes"], second["axes"])
        self.assertNotEqual(first["host_binding"]["binding_sha256"], second["host_binding"]["binding_sha256"])
        for document in (first, second):
            self.check(document, 0, "complete-eligible")
        first["axis_results"][0]["attempts"][0]["trace_evidence"] = None
        self.check(first, 2, "partial")

    def test_reject_misbound_attempts(self):
        for field, error in (("host_id", "ATTEMPT_BINDING_MISMATCH"),
                             ("adapter_ref", "ATTEMPT_BINDING_MISMATCH"),
                             ("input_sha256", "TRACE_BINDING_MISMATCH"),
                             ("native_executor_identity", "EXECUTOR_IDENTITY_COLLISION")):
            with self.subTest(field=field):
                document = fixture("A")
                first, second = [row["attempts"][0] for row in document["axis_results"]]
                if field == "input_sha256":
                    first["trace_evidence"][field] = second["trace_evidence"][field]
                elif field == "native_executor_identity":
                    first[field] = first["trace_evidence"][field] = second[field]
                else:
                    first[field] = fixture("B")["host_binding"][field]
                self.check(document, 1, "invalid", error)
