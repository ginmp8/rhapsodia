"""Synthetic unit inputs only. No provider observations."""
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/validate_evidence.py"
assess = runpy.run_path(str(SCRIPT))["assess"]


def at(second):
    return f"2026-01-01T00:00:{second:02}Z"


class Delivery(unittest.TestCase):
    def setUp(self):
        run = dict(repository="test/repo", sha="a"*40, run_id="test/1", attempt="2")
        artifact = dict(run, artifact_id="test/2", digest="sha256:"+"b"*64)
        target = dict(artifact, environment="test")
        self.event = dict(target, id="one", kind="deploy", result="success", time=at(3))
        self.data = dict(target=target, cutoff=at(3), observed_at=at(6),
                         include_deployments=True, coverage=dict.fromkeys(
                             ("build", "artifact", "deployment"), "complete"),
                         build=dict(run, source_kind="commit", result="success", time=at(1)),
                         artifact=dict(artifact, time=at(2)), events=[self.event])

    def test_cli_build_only(self):
        d = self.data
        for k in ("artifact", "events", "include_deployments"):
            del d[k]
        d["coverage"] = {"build": "complete"}
        for k in ("artifact_id", "digest", "environment"):
            del d["target"][k]
        self.assertEqual(self.cli(0)["deployment"], "not-requested")
        d["include_deployments"] = True
        self.assertEqual(self.cli(2)["deployment"], "unknown")

    def cli(self, code):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bundle.json"
            path.write_text(json.dumps(self.data), encoding="utf-8")
            proc = subprocess.run([sys.executable, "-I", "-S", "-B", str(SCRIPT),
                                   "--input", str(path)], capture_output=True, text=True, cwd=folder)
        self.assertEqual(proc.returncode, code, proc.stderr)
        return json.loads(proc.stdout)

    def test_exact_chain(self):
        for row in (self.data["build"], self.data["artifact"], self.event):
            for key in row.keys() & self.data["target"].keys():
                with self.subTest(key=key):
                    value = row.pop(key)
                    self.assertEqual(assess(self.data)["deployment"], "unknown")
                    row[key] = value+"x"
                    with self.assertRaises(ValueError):
                        assess(self.data)
                    row[key] = value

    def test_coverage(self):
        for stage in self.data["coverage"]:
            self.data["coverage"][stage] = "partial"
            self.assertEqual(assess(self.data)["deployment"], "unknown")
            self.data["coverage"][stage] = "complete"

    def test_content(self):
        self.assertEqual(assess(self.data)["artifact"], "metadata-only")
        self.data["artifact"]["measured_digest"] = self.event["digest"]
        self.assertEqual(assess(self.data)["artifact"], "content-verified")
        self.data["artifact"]["measured_digest"] = "sha256:"+"c"*64
        self.assertEqual(self.cli(2)["status"], "invalid")

    def test_no_inference(self):
        for events in ([], [dict(self.event, result="failure")], [dict(self.event, kind="unknown")]):
            self.assertEqual(assess(dict(self.data, events=events))["deployment"], "unknown")
        self.data["build"]["source_kind"] = "synthetic-pr-merge"
        self.assertEqual(assess(self.data)["deployment"], "unknown")

    def test_time(self):
        self.data["cutoff"] = "2025-12-31T19:00:03-05:00"
        self.assertEqual(self.cli(0)["deployment"], "deployed")
        self.event["time"] = at(4)
        self.assertEqual(assess(self.data)["deployment"], "excluded-by-cutoff")
        for row in (self.event, self.data["artifact"], self.data["build"]):
            old = row["time"]
            for bad in (at(7), at(2)[:-1]):
                row["time"] = bad
                with self.assertRaises(ValueError):
                    assess(self.data)
            row["time"] = old

    def test_history(self):
        rollback = dict(self.event, id="two", kind="rollback", time=at(4))
        retry = dict(self.event, id="three", kind="redeploy", time=at(5))
        self.data["events"] += [retry, rollback, self.event.copy()]
        for second, state in [(3, "deployed"), (4, "rolled-back"), (5, "deployed")]:
            result = assess(dict(self.data, cutoff=at(second)))
            self.assertEqual(len(result["events"]), 3)
            self.assertEqual(result["deployment"], state)
        rollback["time"] = at(3)
        with self.assertRaises(ValueError):
            assess(self.data)
        rollback["id"] = "one"
        with self.assertRaises(ValueError):
            assess(self.data)

    def test_invalid_order_and_bounds(self):
        for row, key, bad in [(self.data, "cutoff", at(7)),
                              (self.event, "time", at(1)),
                              (self.data["target"], "sha", "abc")]:
            old = row[key]
            row[key] = bad
            with self.assertRaises(ValueError):
                assess(self.data)
            row[key] = old

    def test_unresolved_rollback(self):
        self.data["events"].append(dict(self.event, id="two", kind="rollback",
                                        time=at(4), result="unknown"))
        self.assertEqual(assess(self.data)["deployment"], "deployed")
        self.data["cutoff"] = at(4)
        self.assertEqual(assess(self.data)["deployment"], "unknown")

    def test_late_ci(self):
        self.data["build"]["time"] = at(4)
        for second, expected in [(3, ("excluded-by-cutoff", "unknown", "unknown")),
                                 (4, ("success", "metadata-only", "deployed"))]:
            with self.subTest(second=second):
                receipt = assess(dict(self.data, cutoff=at(second)))
                self.assertEqual(tuple(receipt[k] for k in ("build", "artifact", "deployment")), expected)

    def test_fraction_precision(self):
        from unittest.mock import patch
        instant = assess.__globals__["instant"]
        parser = instant.__globals__["datetime"]
        for width in range(1, 7):
            fraction = "123456"[:width]
            stamp = "2026-01-01T01:00:03." + fraction + "+01:00"
            with self.subTest(width=width), patch.dict(instant.__globals__, datetime=unittest.mock.Mock(wraps=parser)) as scope:
                self.assertEqual(instant(stamp), parser.fromisoformat(at(3)[:-1] + "+00:00").replace(
                    microsecond=int(fraction.ljust(6, "0"))))
                scope["datetime"].fromisoformat.assert_called_once_with(
                    stamp.replace(fraction + "+", fraction.ljust(6, "0") + "+"))

    def test_orphan_rollback(self):
        self.event["kind"] = "rollback"
        self.assertEqual(assess(self.data)["deployment"], "unknown")

    def test_future_chain(self):
        self.data["cutoff"] = at(1)
        for stage in ("artifact", "deployment"):
            with self.subTest(stage=stage):
                self.assertEqual(assess(self.data)[stage], "excluded-by-cutoff")
            for coverage in ("unknown", "partial"):
                self.data["coverage"][stage] = coverage
                self.assertEqual(assess(self.data)["deployment"], "unknown")
            self.data["coverage"][stage] = "complete"

    def test_incomplete_event_time(self):
        extra = {}
        self.data["events"].append(extra)
        for value in (None, at(3), at(4)):
            if value:
                extra["time"] = value
            expected = "deployed" if value == at(4) else "unknown"
            self.assertEqual(assess(self.data)["deployment"], expected)
        for bad in (dict(time=at(7)), dict(time="bad"), dict(time=at(4), attempt="3"),
                    dict(time=at(4), result="bad"), dict(time=at(1))):
            with self.assertRaises(ValueError):
                assess(dict(self.data, events=[self.event, bad]))
