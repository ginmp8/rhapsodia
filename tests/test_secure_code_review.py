import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPTS = Path(__file__).resolve().parents[1] / "skills/secure-code-review/scripts"
TOKEN = "ghp_" + "ABC123" * 6


class ScannerCoverage(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in ("candidate.blood", "control.txt", "unknown.xyz", "node_modules/ignored.blood"):
            path = self.root / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes((TOKEN + "\n").encode())

    def validate(self, raw, validator):
        self.assertFalse(TOKEN in raw)
        report = self.root / "report.json"
        report.write_text(raw, encoding="utf-8")
        subprocess.run([sys.executable, SCRIPTS / validator, report], check=True, capture_output=True)
        report.unlink()
        return json.loads(raw)

    def scan(self, name=""):
        raw = subprocess.check_output(
            [sys.executable, SCRIPTS / "scan_secrets.py", self.root / name, "--format", "json"],
            text=True,
        )
        return self.validate(raw, "validate_scan_result.py")

    def scan_with_timeout(self, target, timeout=2):
        target = self.root / target if isinstance(target, str) else target
        completed = subprocess.run(
            [sys.executable, SCRIPTS / "scan_secrets.py", target, "--format", "json"],
            check=True,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return self.validate(completed.stdout, "validate_scan_result.py")

    def test_same_bytes_as_blood_and_text(self):
        for name in ("control.txt", "candidate.blood"):
            with self.subTest(name=name):
                result = self.scan(name)
                self.assertEqual(result["status"], "complete")
                self.assertEqual(result["scan_stats"], {
                    "files_considered": 1, "files_scanned": 1, "files_skipped": 0, "findings": 1,
                })
                finding, = result["findings"]
                self.assertEqual(finding["rule"], "github_token")
                self.assertIn("<redacted>", finding["evidence"])

    def test_explicit_unsupported_file(self):
        result = self.scan("unknown.xyz")
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["scan_stats"], {
            "files_considered": 1, "files_scanned": 0, "files_skipped": 1, "findings": 0,
        })
        self.assertEqual(result["skipped"], [{"path": "unknown.xyz", "reason": "unsupported-type"}])

    def test_directory_counts_only_supported_candidates_outside_ignored_dirs(self):
        result = self.scan()
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["scan_stats"]["files_considered"], 2)
        self.assertCountEqual([f["path"] for f in result["findings"]], ["candidate.blood", "control.txt"])

    @unittest.skipUnless(os.name == "posix" and hasattr(os, "mkfifo"), "POSIX FIFO support required")
    def test_explicit_supported_fifo_is_partial_without_reading(self):
        fifo = self.root / "selected.blood"
        os.mkfifo(fifo)

        result = self.scan_with_timeout(fifo)

        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["scan_stats"], {
            "files_considered": 1, "files_scanned": 0, "files_skipped": 1, "findings": 0,
        })
        self.assertEqual(result["skipped"], [{"path": fifo.name, "reason": "unsupported-type"}])

    @unittest.skipUnless(os.name == "posix" and hasattr(os, "mkfifo"), "POSIX FIFO support required")
    def test_explicit_unsupported_fifo_is_partial(self):
        fifo = self.root / "selected.unknown"
        os.mkfifo(fifo)

        result = self.scan_with_timeout(fifo)

        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["scan_stats"], {
            "files_considered": 1, "files_scanned": 0, "files_skipped": 1, "findings": 0,
        })
        self.assertEqual(result["skipped"], [{"path": fifo.name, "reason": "unsupported-type"}])

    @unittest.skipUnless(os.name == "posix" and hasattr(os, "mkfifo"), "POSIX FIFO support required")
    def test_directory_reports_supported_and_unsupported_fifos(self):
        supported_fifo = self.root / "source.blood"
        unsupported_fifo = self.root / "special.unknown"
        os.mkfifo(supported_fifo)
        os.mkfifo(unsupported_fifo)

        result = self.scan_with_timeout(self.root)

        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["scan_stats"], {
            "files_considered": 4, "files_scanned": 2, "files_skipped": 2, "findings": 2,
        })
        self.assertCountEqual(result["skipped"], [
            {"path": supported_fifo.name, "reason": "unsupported-type"},
            {"path": unsupported_fifo.name, "reason": "unsupported-type"},
        ])
        self.assertTrue(all("<redacted>" in finding["evidence"] for finding in result["findings"]))

    def test_history_scans_added_blood_lines(self):
        history = importlib.import_module("skills.secure-code-review.scripts.scan_git_history")
        diff = f"@@SCR_COMMIT@@{'a' * 40}\n+++ b/candidate.blood\n@@ -0,0 +1 @@\n+{TOKEN}\n"
        with patch.object(history.shutil, "which", return_value="git"), patch.object(
            history.subprocess, "run", side_effect=[
                subprocess.CompletedProcess([], 0, "true"), subprocess.CompletedProcess([], 0, diff),
            ],
        ):
            result = history.scan(self.root, "HEAD")
        self.validate(json.dumps(result), "validate_history_scan_result.py")
        finding, = result["findings"]
        self.assertEqual((finding["path"], finding["rule"]), ("candidate.blood", "github_token"))
        self.assertIn("<redacted>", finding["evidence"])
