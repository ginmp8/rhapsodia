"""Residue regression oracles for issue #75 (F1/F2 side effects).

Baseline is expected to be RED for the preflight/staging residue cases.
The trusted checked-in packager module is imported directly from this packet
with stdlib importlib solely to mock its read/manifest, mkdir, and commit
boundaries. The temp target is a synthetic copy of the packet skill; the
target's bundled validator is never executed. Recovery markers intentionally
left by a recovery-aware implementation are preserved, not required deleted.
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1] / "skills/bug-security-hunter"
PACK = ROOT / "scripts/package_skill.py"

_spec = importlib.util.spec_from_file_location("trusted_package_skill", PACK)
pack = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pack)


class PackagingResidue(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.target = shutil.copytree(ROOT, self.base / "candidate")
        self.output = self.base / "archives/result.zip"
        self.receipt = self.base / "records/result.json"
        self.keep_file = self.base / "keep/sentinel.txt"
        self.keep_file.parent.mkdir(parents=True)
        self.keep_file.write_bytes(b"keep")

    def run_main(self, failure=r"^FAIL: packaging filesystem error$"):
        argv = [
            str(PACK), "--validate", "--target", str(self.target),
            "--output", str(self.output), "--receipt", str(self.receipt),
        ]
        with patch.object(sys, "argv", argv), \
                contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()) as stderr, \
                self.assertRaisesRegex(SystemExit, failure) as raised:
            pack.main()
        self.assertNotIn("Traceback", str(raised.exception.code))
        self.assertNotIn("Traceback", stderr.getvalue())

    def test_read_failure_after_trusted_validation_leaves_no_created_dirs(self):
        validated = []
        real_validate = pack.validate_target

        def record_validate(target):
            real_validate(target)
            validated.append(target)

        with patch.object(pack, "validate_target", side_effect=record_validate), \
                patch.object(pack, "tree_manifest",
                             side_effect=OSError("simulated target read failure")):
            self.run_main()
        self.assertEqual(validated, [self.target.resolve()])
        self.assertFalse(self.output.parent.exists())
        self.assertFalse(self.receipt.parent.exists())
        self.assertFalse(self.output.exists())
        self.assertFalse(self.receipt.exists())
        self.assertEqual(self.keep_file.read_bytes(), b"keep")

    def test_second_parent_mkdir_failure_rolls_back_created_output_parent(self):
        blocker = self.base / "blocker"
        blocker.write_bytes(b"preexisting regular ancestor")
        self.receipt = blocker / "records/result.json"
        self.run_main()
        self.assertFalse(self.output.parent.exists())
        self.assertFalse(self.receipt.parent.exists())
        self.assertFalse(self.output.exists())
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-B", str(PACK), "--validate",
             "--target", str(self.target), "--output", str(self.output),
             "--receipt", str(self.receipt)],
            capture_output=True, text=True, timeout=45)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr, "FAIL: packaging filesystem error\n")
        self.assertFalse(self.output.parent.exists())
        self.assertEqual(blocker.read_bytes(), b"preexisting regular ancestor")
        self.assertEqual(self.keep_file.read_bytes(), b"keep")

    def test_second_commit_replace_failure_preserves_prior_outputs_and_unrelated(self):
        self.output.parent.mkdir(parents=True)
        self.receipt.parent.mkdir(parents=True)
        prior_output = b"prior archive bytes"
        prior_receipt = b"prior receipt bytes"
        self.output.write_bytes(prior_output)
        self.receipt.write_bytes(prior_receipt)
        output_unrelated = self.output.parent / "unrelated.txt"
        receipt_unrelated = self.receipt.parent / "unrelated.json"
        output_unrelated.write_bytes(b"output unrelated")
        receipt_unrelated.write_bytes(b"receipt unrelated")

        receipt_resolved = self.receipt.resolve()
        real_replace = os.replace

        def fail_second_commit(src, dst, *args, **kwargs):
            src_path = Path(src)
            dst_path = Path(dst)
            if (dst_path.resolve(strict=False) == receipt_resolved
                    and src_path.name.startswith(f".{self.receipt.name}.candidate-")):
                raise OSError("simulated second output commit failure")
            return real_replace(src, dst, *args, **kwargs)

        with patch.object(pack.os, "replace", side_effect=fail_second_commit):
            self.run_main(r"^FAIL: commit failed: simulated second output commit failure; recovery: failed candidate preserved at .+$")

        self.assertEqual(self.output.read_bytes(), prior_output)
        self.assertEqual(self.receipt.read_bytes(), prior_receipt)
        self.assertEqual(output_unrelated.read_bytes(), b"output unrelated")
        self.assertEqual(receipt_unrelated.read_bytes(), b"receipt unrelated")
        self.assertEqual(self.keep_file.read_bytes(), b"keep")
        # Recovery markers (.failed-<pid> / .last-good-<pid>) are intentional
        # recoverable data and are allowed to remain; only unrelated paths and
        # prior outputs are part of this oracle.
        expected_prior = {
            self.output.parent: ({"result.zip", "unrelated.txt"},
                                 r"^\.result\.zip\.(failed|last-good)-\d+$"),
            self.receipt.parent: ({"result.json", "unrelated.json"},
                                  r"^\.result\.json\.(failed|last-good)-\d+$"),
        }
        for directory, (prior_names, pattern) in expected_prior.items():
            for entry in directory.iterdir():
                if entry.name not in prior_names:
                    self.assertRegex(entry.name, pattern)

    def test_partial_parent_creation(self):
        self.output = self.base / "shared/a/b/result.zip"
        self.receipt = self.base / "shared/c/d/result.json"
        original = Path.mkdir
        attempts = []

        def mkdir(path, *args, **kwargs):
            attempts.append(path)
            if path == self.receipt.parent:
                raise PermissionError("simulated mkdir failure")
            original(path, *args, **kwargs)

        with patch.object(Path, "mkdir", mkdir):
            self.run_main()
        self.assertIn(self.output.parent, attempts)
        self.assertIn(self.receipt.parent, attempts)
        self.assertFalse((self.base / "shared").exists())

    def test_second_tempfile_failure_closes_first_and_preserves_existing_parent(self):
        self.output.parent.mkdir()
        original = tempfile.mkstemp
        created = []

        def allocate(**kwargs):
            if created:
                raise OSError("simulated second allocation failure")
            created.append(original(**kwargs))
            return created[0]

        with patch.object(pack.tempfile, "mkstemp", side_effect=allocate) as allocate_mock:
            self.run_main()
        self.assertEqual(allocate_mock.call_count, 2)
        with self.assertRaises(OSError):
            os.fstat(created[0][0])
        self.assertEqual(list(self.output.parent.iterdir()), [])
        self.assertFalse(self.receipt.parent.exists())

    def test_staging_failure_preserves_new_content(self):
        marker = self.output.parent / "unrelated"

        def fail_write(path):
            marker.write_bytes(b"keep")
            raise OSError("simulated sync failure")

        with patch.object(pack, "fsync_file", side_effect=fail_write):
            self.run_main()
        self.assertEqual(list(self.output.parent.iterdir()), [marker])
        self.assertEqual(marker.read_bytes(), b"keep")
        self.assertFalse(self.receipt.parent.exists())

    def test_new_output_rollback_retains_failed_candidate(self):
        original = os.replace

        def replace(src, dst):
            if dst == self.receipt:
                raise OSError("receipt failure")
            original(src, dst)

        with patch.object(pack.os, "replace", side_effect=replace):
            self.run_main(r"^FAIL: commit failed: receipt failure; recovery: failed candidate preserved at .+$")
        failed = self.output.with_name(f".{self.output.name}.failed-{os.getpid()}")
        self.assertEqual(list(self.output.parent.iterdir()), [failed])
        pack.validate_archive(failed)
        self.assertFalse(self.receipt.parent.exists())

    def test_existing_recovery_markers_are_never_replaced(self):
        self.output.parent.mkdir()
        self.output.write_bytes(b"prior")
        for kind in ("failed", "last-good"):
            with self.subTest(kind=kind):
                marker = self.output.with_name(f".{self.output.name}.{kind}-{os.getpid()}")
                marker.write_bytes(b"recoverable")
                self.run_main(r"^FAIL: commit failed: .+; recovery: no recovery paths required$")
                self.assertEqual(marker.read_bytes(), b"recoverable")
                self.assertEqual(self.output.read_bytes(), b"prior")
                self.assertFalse(self.receipt.parent.exists())
                marker.unlink()

    def test_validator_provenance(self):
        trusted = shutil.copytree(ROOT, self.base / "trusted")
        script = trusted / "scripts/package_skill.py"
        validator = script.with_name("validate_skill_package.py")
        with patch.object(pack, "__file__", str(script)), patch.object(pack.subprocess, "run") as run:
            with self.assertRaisesRegex(SystemExit, "ancestor of the trusted package"):
                pack.validate_target(self.base)
            (self.base / "alias").hardlink_to(validator)
            with self.assertRaisesRegex(SystemExit, "regular bundled validator"):
                pack.validate_target(self.target)
            run.assert_not_called()

    def test_stable_success_control(self):
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-B", str(PACK), "--validate",
             "--target", str(self.target), "--output", str(self.output),
             "--receipt", str(self.receipt)],
            capture_output=True, text=True, timeout=45)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        archive = self.output.read_bytes()
        receipt = json.loads(self.receipt.read_text(encoding="utf-8"))
        prior = self.receipt.read_bytes()
        subprocess.run(result.args, check=True, capture_output=True, timeout=45)
        self.assertEqual((self.output.read_bytes(), self.receipt.read_bytes()), (archive, prior))
        self.assertEqual(receipt["archive_sha256"], hashlib.sha256(archive).hexdigest())
        self.assertEqual(self.keep_file.read_bytes(), b"keep")
        self.assertFalse(list(self.output.parent.glob(".result.zip.failed-*")))
        self.assertFalse(list(self.receipt.parent.glob(".result.json.failed-*")))


if __name__ == "__main__":
    unittest.main()
