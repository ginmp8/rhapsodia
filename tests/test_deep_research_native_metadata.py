import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.project_deep_research_native_metadata import (
    MAX_INPUT_BYTES,
    PROJECTED_CHAT_LINE,
    PROJECTED_SHA256,
    SOURCE_CHAT_LINE,
    SOURCE_SHA256,
    ProjectionError,
    project_bytes,
    read_input_file,
)


SOURCE = (
    b"interface:\n"
    b"  display_name: Deep Research Suite\n"
    b"  short_description: Plan, execute, validate, and report deep research\n"
    b"  icon_small: assets/icon.svg\n"
    b"  icon_large: assets/icon.svg\n"
    b"policy:\n"
    b"  allow_implicit_invocation: true\n"
    b"  products:\n"
    b"  - CHAT\n"
    b"  - CODEX\n"
)
PROJECTED = SOURCE.replace(SOURCE_CHAT_LINE, PROJECTED_CHAT_LINE, 1)
ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "project_deep_research_native_metadata.py"


class DeepResearchNativeMetadataTests(unittest.TestCase):
    def test_pinned_source_projects_with_only_the_chat_line_changed(self):
        self.assertEqual(hashlib.sha256(SOURCE).hexdigest(), SOURCE_SHA256)
        self.assertEqual(hashlib.sha256(PROJECTED).hexdigest(), PROJECTED_SHA256)
        self.assertEqual(project_bytes(SOURCE), PROJECTED)

        source_offset = SOURCE.index(SOURCE_CHAT_LINE)
        projected_offset = PROJECTED.index(PROJECTED_CHAT_LINE)
        self.assertEqual(PROJECTED[:projected_offset], SOURCE[:source_offset])
        self.assertEqual(
            PROJECTED[projected_offset + len(PROJECTED_CHAT_LINE):],
            SOURCE[source_offset + len(SOURCE_CHAT_LINE):],
        )
        self.assertIn(b"  allow_implicit_invocation: true\n", PROJECTED)
        self.assertIn(b"  - CODEX\n", PROJECTED)

    def test_exact_projected_input_is_idempotent(self):
        self.assertEqual(project_bytes(PROJECTED), PROJECTED)

    def test_rejects_unknown_duplicate_and_changed_content(self):
        invalid_inputs = (
            SOURCE.replace(b"  - CODEX\n", b"  - api\n"),
            SOURCE.replace(b"  - CODEX\n", b"  - CODEX\n  - CHAT\n"),
            SOURCE.replace(
                b"  allow_implicit_invocation: true\n",
                b"  allow_implicit_invocation: false\n",
            ),
            SOURCE.replace(b"Deep Research Suite", b"Other Skill"),
            SOURCE.replace(b"policy:\n", b"policy:\napi:\n  enabled: true\n"),
        )
        for data in invalid_inputs:
            with self.subTest(data=data):
                with self.assertRaises(ProjectionError):
                    project_bytes(data)

    def test_rejects_oversized_input(self):
        with self.assertRaises(ProjectionError):
            project_bytes(b"x" * (MAX_INPUT_BYTES + 1))

        with tempfile.TemporaryDirectory() as directory:
            oversized = Path(directory) / "oversized.yaml"
            oversized.write_bytes(b"x" * (MAX_INPUT_BYTES + 1))
            with self.assertRaises(ProjectionError):
                read_input_file(str(oversized))

    def test_cli_writes_projection_to_stdout_and_does_not_overwrite_files(self):
        with tempfile.TemporaryDirectory() as directory:
            source_path = Path(directory) / "source.yaml"
            output_path = Path(directory) / "must-not-change.yaml"
            source_path.write_bytes(SOURCE)
            output_path.write_bytes(b"sentinel")

            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "--input", str(source_path)],
                cwd=ROOT,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8"))
            self.assertEqual(result.stdout, PROJECTED)
            self.assertEqual(source_path.read_bytes(), SOURCE)
            self.assertEqual(output_path.read_bytes(), b"sentinel")

            rejected = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(SCRIPT),
                    "--input",
                    str(source_path),
                    "--output",
                    str(output_path),
                ],
                cwd=ROOT,
                capture_output=True,
                check=False,
            )
            self.assertEqual(rejected.returncode, 2)
            self.assertEqual(rejected.stdout, b"")
            self.assertNotIn(str(source_path).encode(), rejected.stderr)
            self.assertNotIn(str(output_path).encode(), rejected.stderr)
            self.assertEqual(output_path.read_bytes(), b"sentinel")

    def test_cli_rejects_symlinks_without_disclosing_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            source_path = Path(directory) / "source.yaml"
            symlink_path = Path(directory) / "alias.yaml"
            source_path.write_bytes(SOURCE)
            symlink_path.symlink_to(source_path)

            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "--input", str(symlink_path)],
                cwd=ROOT,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, b"")
            self.assertNotIn(str(symlink_path).encode(), result.stderr)
            self.assertNotIn(str(source_path).encode(), result.stderr)


if __name__ == "__main__":
    unittest.main()
