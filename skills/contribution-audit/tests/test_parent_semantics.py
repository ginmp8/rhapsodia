"""Offline domain checks. No host or delegated execution claims."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import test_collect

PARENT = Path(__file__).resolve().parents[1]
BEFORE = "2025-03-01T05:01:00Z"
MERGE = "2025-03-01T05:02:00Z"
BUILD = "2025-03-01T05:03:00Z"
OBSERVED = "2025-03-01T05:10:00Z"


class Direct(unittest.TestCase):
    def setUp(self):
        history = test_collect.History()
        self.addCleanup(history.doCleanups)
        history.setUp()
        sha = history.commit("parser")
        history.git("branch", "alias")
        self.rows = [history.collect("--sha", sha, "--ref", "refs/heads/" + ref)
                     ["commits"][0] for ref in ("main", "alias")]
        self.run_target = dict(repository="owner/repo", sha=sha, run_id="ci/1", attempt="1")

    def check_cli(self, axis, bundle, expected=0, *flags):
        script = PARENT.parent / ("contribution-audit-" + axis) / "scripts/validate_evidence.py"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bundle.json"
            path.write_text(json.dumps(bundle), encoding="utf-8")
            result = subprocess.run([sys.executable, "-I", "-S", "-B", script,
                                     "--input", path, *flags], capture_output=True, cwd=folder)
        self.assertEqual(result.returncode, expected, (result.stdout, result.stderr))
        return json.loads(result.stdout)

    def test_aliases_cutoff_and_unavailable_worker(self):
        repo = self.run_target["repository"]
        contributions = [dict(repository=repo, sha=r["sha"], parents=r["parents"],
                              baseline_sha=r["parents"][0], source_time=r["committer_date"],
                              delta=r["delta"]) for r in self.rows]
        sha = self.run_target["sha"]
        events = [dict(id="github:pr:" + i, provider="github", repository=repo,
                       kind="integration", event_time=MERGE, coverage="complete",
                       merged=True, base_ref="refs/heads/main", base_sha=contributions[0]["baseline_sha"],
                       contribution_shas=[sha], integrated_sha=sha) for i in ("1", "2")]
        bundle = dict(schema="contribution-audit-integration/evidence-bundle-v1",
                      repository=repo, observed_at=OBSERVED, contributions=contributions,
                      events=events + events[:1])
        for cutoff, count in [(BEFORE, 0), (MERGE, 1)]:
            bundle["cutoff"] = cutoff
            receipt = self.check_cli("integration", bundle)
            self.assertEqual(len(receipt["events"]), 2)
            self.assertEqual(receipt["totals"]["code_contributions_counted"], 1)
            self.assertEqual(receipt["totals"]["integrated_contributions_counted"], count)
        missing = self.check_cli("integration", bundle, 2, "--require-worker")
        self.assertEqual(missing["status"], "unknown")
        incomplete = dict(bundle, cutoff=BEFORE, events=[dict(events[0], coverage="partial")])
        unknown = self.check_cli("integration", incomplete, 2)
        self.assertEqual(unknown["contributions"][0]["integration"]["status"], "unknown")
        contributions[1]["source_time"] = BEFORE
        self.assertEqual(self.check_cli("integration", bundle, 2)["status"], "conflicting")

    def test_ci_only(self):
        bundle = dict(target=self.run_target, cutoff=BUILD, observed_at=OBSERVED,
                      coverage=dict(build="complete"), build=dict(self.run_target,
                      time=BUILD, source_kind="commit", result="success"))
        self.assertEqual(self.check_cli("delivery", bundle)["deployment"], "not-requested")
        bundle["include_deployments"] = True
        self.assertEqual(self.check_cli("delivery", bundle, 2)["deployment"], "unknown")

    def test_rollback_and_synthetic_source(self):
        artifact = dict(self.run_target, artifact_id="ci/a", digest="sha256:" + "b" * 64)
        target = dict(artifact, environment="production")
        deploy = dict(target, id="ci/d", time=BUILD, kind="deploy", result="success")
        rollback = dict(deploy, id="ci/r", time=OBSERVED, kind="rollback")
        bundle = dict(target=target, observed_at=OBSERVED, include_deployments=True,
                      coverage=dict.fromkeys(("build", "artifact", "deployment"), "complete"),
                      build=dict(self.run_target, time=BUILD, source_kind="commit", result="success"),
                      artifact=dict(artifact, time=BUILD), events=[rollback, deploy, deploy])
        for cutoff, state in [(BUILD, "deployed"), (OBSERVED, "rolled-back")]:
            bundle["cutoff"] = cutoff
            self.assertEqual(self.check_cli("delivery", bundle)["deployment"], state)
        bundle["build"]["source_kind"] = "synthetic-pr-merge"
        self.assertEqual(self.check_cli("delivery", bundle, 2)["deployment"], "unknown")
