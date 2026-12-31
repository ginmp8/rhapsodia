import hashlib
import importlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1] / "skills/bug-security-hunter"
PACK = ROOT / "scripts/package_skill.py"
VALIDATOR = "scripts/validate_skill_package.py"


class Packaging(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.target = shutil.copytree(ROOT, self.base / "candidate")
        self.output = self.base / "archives/result.zip"
        self.receipt = self.base / "records/result.json"

    def package(self, target=None, script=PACK, success=False):
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-B", script, "--validate", "--target", target or self.target,
             "--output", self.output, "--receipt", self.receipt],
            capture_output=True, text=True, timeout=45)
        self.assertEqual(result.returncode == 0, success, result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_self_package_and_preserve_last_good(self):
        self.package(ROOT, success=True)
        archive = self.output.read_bytes()
        self.package(success=True)
        self.assertEqual(self.output.read_bytes(), archive)
        receipt = self.receipt.read_bytes()
        self.assertEqual(json.loads(receipt)["archive_sha256"], hashlib.sha256(archive).hexdigest())
        (self.target / "SKILL.md").unlink()
        self.package()
        self.assertEqual((self.output.read_bytes(), self.receipt.read_bytes()), (archive, receipt))

    def test_target_script_is_data(self):
        marker = self.base / "marker"
        (self.target / VALIDATOR).write_text(f"open({str(marker)!r}, 'w').close()\n")
        self.package(success=True)
        self.assertFalse(marker.exists())
        (self.target / "SKILL.md").write_text("invalid")
        self.output.unlink()
        self.receipt.unlink()
        self.package()
        self.assertFalse(marker.exists())
        self.assertFalse(self.output.exists())
        self.assertFalse(self.receipt.exists())

    def test_invalid_tree_creates_no_directories(self):
        (self.target / "link").symlink_to(self.base / "missing")
        self.package()
        self.assertFalse(self.output.parent.exists())
        self.assertFalse(self.receipt.parent.exists())

    def test_symlinks_and_aliases(self):
        link = self.base / "link"
        link.symlink_to(self.target, target_is_directory=True)
        self.package(link)
        link.unlink()
        link.symlink_to(self.base / "missing", target_is_directory=True)
        self.package(link)
        for path in (self.output, self.receipt):
            path.parent.mkdir()
            path.symlink_to(self.base / "missing")
            self.package()
            self.assertTrue(path.is_symlink())
            self.assertFalse((self.base / "missing").exists())
            path.unlink()
        self.output.write_bytes(b"old")
        self.receipt.hardlink_to(self.output)
        self.package()
        self.assertTrue(self.output.samefile(self.receipt))
        self.output = self.target / "nested/result.zip"
        self.package()
        self.assertFalse(self.output.parent.exists())

    def test_timeout_is_bounded_and_isolated(self):
        pack = importlib.import_module("skills.bug-security-hunter.scripts.package_skill")
        with patch.object(pack.subprocess, "run", side_effect=subprocess.TimeoutExpired("private", 30)) as run:
            with self.assertRaisesRegex(SystemExit, "^FAIL: bundled package validation failed$"):
                pack.validate_target(self.target)
        self.assertEqual(run.call_args.args[0], [
            sys.executable, "-I", "-S", "-B", str(ROOT / VALIDATOR), str(self.target)])
        self.assertEqual(run.call_args.kwargs["timeout"], 30)

    def test_ambiguous_validator(self):
        trusted = shutil.copytree(ROOT, self.base / "trusted")
        validator = trusted / VALIDATOR
        validator.unlink()
        validator.symlink_to(self.target / VALIDATOR)
        self.package(script=trusted / "scripts/package_skill.py")
        self.assertFalse(self.output.parent.exists())
