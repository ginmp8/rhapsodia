import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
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

    def scan_direct(self, target=None):
        scanner = importlib.import_module("skills.secure-code-review.scripts.scan_secrets")
        result = scanner.scan_target(target or self.root, max_file_bytes=1024 * 1024)
        return self.validate(json.dumps(result), "validate_scan_result.py")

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

    def test_root_walk_error_is_reported_as_relative_coverage_skip(self):
        scanner = importlib.import_module("skills.secure-code-review.scripts.scan_secrets")

        def walk_with_root_error(top, *, topdown, onerror, followlinks):
            self.assertFalse(followlinks)
            onerror(PermissionError(13, "simulated traversal failure", str(top)))
            return iter(())

        with patch.object(scanner.os, "walk", side_effect=walk_with_root_error):
            result = scanner.scan_target(self.root, max_file_bytes=1024 * 1024)
        result = self.validate(json.dumps(result), "validate_scan_result.py")

        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["scan_stats"], {
            "files_considered": 1, "files_scanned": 0, "files_skipped": 1, "findings": 0,
        })
        self.assertEqual(result["skipped"], [{"path": ".", "reason": "read-error"}])
        self.assertNotIn(str(self.root), json.dumps(result["skipped"]))

    def test_nested_walk_errors_are_relative_sorted_deduplicated_and_keep_siblings(self):
        scanner = importlib.import_module("skills.secure-code-review.scripts.scan_secrets")
        for name in ("z-locked", "a-locked"):
            (self.root / name).mkdir()

        def walk_with_nested_errors(top, *, topdown, onerror, followlinks):
            self.assertTrue(topdown)
            self.assertFalse(followlinks)
            yield str(top), ["z-locked", "a-locked", "node_modules"], [
                "candidate.blood", "control.txt", "unknown.xyz",
            ]
            for name in ("z-locked", "a-locked", "z-locked"):
                onerror(PermissionError(13, "simulated traversal failure", str(Path(top) / name)))

        with patch.object(scanner.os, "walk", side_effect=walk_with_nested_errors):
            result = scanner.scan_target(self.root, max_file_bytes=1024 * 1024)
        result = self.validate(json.dumps(result), "validate_scan_result.py")

        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["scan_stats"], {
            "files_considered": 4, "files_scanned": 2, "files_skipped": 2, "findings": 2,
        })
        self.assertEqual(result["skipped"], [
            {"path": "a-locked", "reason": "read-error"},
            {"path": "z-locked", "reason": "read-error"},
        ])
        self.assertEqual([item["path"] for item in result["findings"]], ["candidate.blood", "control.txt"])
        self.assertNotIn(str(self.root), json.dumps(result["skipped"]))

    def test_unsupported_suffix_lstat_error_is_not_silently_ignored(self):
        scanner = importlib.import_module("skills.secure-code-review.scripts.scan_secrets")
        unknown = self.root / "unstatable.xyz"
        unknown.write_text("ordinary text\n", encoding="utf-8")
        real_lstat = Path.lstat

        def fail_unknown(path, *args, **kwargs):
            if path == unknown:
                raise PermissionError(13, "simulated metadata failure", str(path))
            return real_lstat(path, *args, **kwargs)

        with patch.object(Path, "lstat", new=fail_unknown):
            result = scanner.scan_target(self.root, max_file_bytes=1024 * 1024)
        result = self.validate(json.dumps(result), "validate_scan_result.py")

        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["scan_stats"], {
            "files_considered": 3, "files_scanned": 2, "files_skipped": 1, "findings": 2,
        })
        self.assertEqual(result["skipped"], [{"path": "unstatable.xyz", "reason": "read-error"}])

    def test_directory_symlink_is_skipped_and_target_is_not_read(self):
        external = self.root.parent / (self.root.name + "-outside")
        external.mkdir()
        self.addCleanup(lambda: __import__("shutil").rmtree(external, ignore_errors=True))
        (external / "outside.blood").write_text(TOKEN + "\n", encoding="utf-8")
        link = self.root / "linked-directory"
        try:
            os.symlink(external, link, target_is_directory=True)
        except (NotImplementedError, OSError) as exc:
            self.skipTest(f"directory symlinks unavailable: {exc}")

        result = self.scan_direct()

        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["scan_stats"], {
            "files_considered": 3, "files_scanned": 2, "files_skipped": 1, "findings": 2,
        })
        self.assertEqual(result["skipped"], [{"path": "linked-directory", "reason": "symlink"}])
        self.assertEqual({item["path"] for item in result["findings"]}, {"candidate.blood", "control.txt"})
        self.assertNotIn(str(self.root), json.dumps(result["skipped"]))

    def test_reparse_directory_is_pruned_before_walk_descent(self):
        scanner = importlib.import_module("skills.secure-code-review.scripts.scan_secrets")
        reparse = self.root / "mock-junction"
        reparse.mkdir()
        (reparse / "outside.blood").write_text(TOKEN + "\n", encoding="utf-8")
        real_lstat = Path.lstat

        def mark_as_reparse(path, *args, **kwargs):
            if path == reparse:
                return SimpleNamespace(st_mode=0o040000 | 0o700, st_file_attributes=0x400)
            return real_lstat(path, *args, **kwargs)

        with patch.object(Path, "lstat", new=mark_as_reparse):
            result = scanner.scan_target(self.root, max_file_bytes=1024 * 1024)
        result = self.validate(json.dumps(result), "validate_scan_result.py")

        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["scan_stats"], {
            "files_considered": 3, "files_scanned": 2, "files_skipped": 1, "findings": 2,
        })
        self.assertEqual(result["skipped"], [{"path": "mock-junction", "reason": "symlink"}])
        self.assertEqual({item["path"] for item in result["findings"]}, {"candidate.blood", "control.txt"})

    def test_root_symlink_is_rejected_before_cli_traversal(self):
        link = self.root.parent / (self.root.name + "-root-link")
        try:
            os.symlink(self.root, link, target_is_directory=True)
        except (NotImplementedError, OSError) as exc:
            self.skipTest(f"directory symlinks unavailable: {exc}")
        self.addCleanup(lambda: link.unlink(missing_ok=True))

        completed = subprocess.run(
            [sys.executable, SCRIPTS / "scan_secrets.py", link, "--format", "json"],
            capture_output=True,
            text=True,
            timeout=2,
        )

        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("Refusing symbolic-link input target", completed.stderr)

    def test_scan_target_does_not_follow_root_symlink(self):
        link = self.root.parent / (self.root.name + "-direct-root-link")
        try:
            os.symlink(self.root, link, target_is_directory=True)
        except (NotImplementedError, OSError) as exc:
            self.skipTest(f"directory symlinks unavailable: {exc}")
        self.addCleanup(lambda: link.unlink(missing_ok=True))

        result = self.scan_direct(link)

        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["scan_stats"], {
            "files_considered": 1, "files_scanned": 0, "files_skipped": 1, "findings": 0,
        })
        self.assertEqual(result["skipped"], [{"path": link.name, "reason": "symlink"}])

    @unittest.skipUnless(os.name == "posix", "POSIX directory permission fixture required")
    def test_inaccessible_directory_is_partial_when_permissions_are_enforced(self):
        locked = self.root / "inaccessible"
        locked.mkdir()
        (locked / "hidden.blood").write_text(TOKEN + "\n", encoding="utf-8")
        os.chmod(locked, 0)
        try:
            if os.access(locked, os.R_OK | os.X_OK):
                self.skipTest("effective user can still traverse the mode-000 fixture")
            result = self.scan_direct()
        finally:
            os.chmod(locked, 0o700)

        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["scan_stats"], {
            "files_considered": 3, "files_scanned": 2, "files_skipped": 1, "findings": 2,
        })
        self.assertEqual(result["skipped"], [{"path": "inaccessible", "reason": "read-error"}])
        self.assertEqual({item["path"] for item in result["findings"]}, {"candidate.blood", "control.txt"})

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


class HistorySelectors(unittest.TestCase):
    def test_invalid_before_probe(self):
        history = importlib.import_module("skills.secure-code-review.scripts.scan_git_history")
        with patch.object(history.subprocess, "run") as run:
            for value in ("", " ", "-", "--allx", "--output=private", "HEAD\n", "a\0", "a\x7f", "a\x85"):
                with self.assertRaisesRegex(RuntimeError, "^Invalid revision selector$"):
                    history.scan(Path("."), value)
            run.assert_not_called()

    def test_disposable_history(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            def git(*args):
                return subprocess.check_output(
                    ["git", "-C", repo, "-c", "user.name=Fixture", "-c", "user.email=test@example.invalid",
                     "-c", "commit.gpgsign=false", *args], text=True).strip()

            git("init", "-q")
            expected = set()
            for name in ("first.txt", "second.txt"):
                (repo / name).write_text(TOKEN + "\n")
                git("add", name)
                git("commit", "-qm", name)
                latest = (git("rev-parse", "HEAD"), name, 1, "github_token")
                expected.add(latest)

            git("branch", "fixture")
            cmd = [sys.executable, SCRIPTS / "scan_git_history.py", repo, "--format=json"]
            marker = repo / "unexpected"
            bad = subprocess.run([*cmd, f"--revision=--output={marker}"], capture_output=True, text=True)
            self.assertFalse(marker.exists())
            self.assertNotEqual(bad.returncode, 0)
            self.assertNotIn(str(marker), bad.stderr)
            for rev in (None, "--all", "HEAD", "refs/heads/fixture", latest[0], "HEAD~1..HEAD"):
                raw = subprocess.check_output(cmd + ([f"--revision={rev}"] if rev else []), text=True)
                self.assertNotIn(TOKEN, raw)
                data = json.loads(raw)
                self.assertEqual(data["revision"], rev or "--all")
                self.assertCountEqual([(f["commit"], f["path"], f["line"], f["rule"])
                                       for f in data["findings"]], {latest} if rev == "HEAD~1..HEAD" else expected)
