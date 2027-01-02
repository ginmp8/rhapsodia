from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import project_codex_skill_metadata as projection
MANIFEST_PATH = ROOT / "scripts" / "codex_metadata_manifest.json"
MANIFEST = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
SKILLS = ROOT / "skills"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class ManifestAndCatalogTests(unittest.TestCase):
    def test_manifest_is_source_owned_and_pinned(self):
        raw = MANIFEST_PATH.read_bytes()
        self.assertEqual(sha(raw), projection.MANIFEST_SHA256)
        self.assertEqual(MANIFEST["schema"], projection.SCHEMA_VERSION)
        self.assertEqual(MANIFEST["issue"], "rhapsodia#78")
        self.assertEqual(MANIFEST["package"], "rhapsodia-0.20.1")
        self.assertEqual(MANIFEST["host"], "codex")
        self.assertEqual(len(MANIFEST["inventory"]), 86)
        self.assertEqual(MANIFEST["counts"]["affected"], 68)
        self.assertEqual(MANIFEST["counts"]["unaffected"], 18)
        self.assertEqual(len(projection.INVENTORY), 86)

    def test_complete_canonical_catalog_counts(self):
        skill_dirs = [path for path in SKILLS.iterdir() if path.is_dir()]
        files = [path for path in SKILLS.rglob("*") if path.is_file()]
        metadata = [path for path in SKILLS.glob("*/agents/openai.yaml") if path.is_file()]
        self.assertEqual(len(skill_dirs), 96)
        self.assertEqual(len(files), 2884)
        baseline = json.loads((ROOT / "docs/releases/source-manifest-0.20.2.json").read_bytes())
        historical = {ROOT / row["path"] for row in baseline["files"] if row["path"].startswith("skills/")}
        self.assertEqual(len(historical), 2844)
        self.assertEqual(set(files) - historical, {SKILLS / path for path in (
            "security-and-governance-review/VERSION",
            "security-and-governance-review/CHANGELOG.md",
            "local-graph-engine/tests/test_shadowing_scope.py",
            "local-graph-engine/tests/test_shadowing_scope_extra.py",
            "test-oracle-engineering/tests/test_causal_negative_oracle.py",
            "ui-authoring/CHANGELOG.md",
            "ui-authoring/SKILL.md",
            "ui-authoring/SOURCE.md",
            "ui-authoring/VERSION",
            "ui-authoring/contracts/integration-manifest.json",
            "ui-authoring/evals/activation-scenarios.json",
            "ui-authoring/evals/orchestration-scenarios.json",
            "ui-authoring/references/ui-construction-contract.md",
            "ui-authoring/references/ui-orchestration-contract.md",
            "ui-authoring/scripts/ui_orchestration_contract.py",
            "ui-authoring/tests/test_scenario_inventory.py",
            "ui-authoring/tests/test_ui_orchestration_contract.py",
            "ui-interaction-accessibility/CHANGELOG.md",
            "ui-interaction-accessibility/SKILL.md",
            "ui-interaction-accessibility/SOURCE.md",
            "ui-interaction-accessibility/VERSION",
            "ui-interaction-accessibility/evals/activation-scenarios.json",
            "ui-interaction-accessibility/references/ui-interaction-accessibility-contract.md",
            "ui-interaction-accessibility/tests/test_specialist_contract.py",
            "ui-surface-design/CHANGELOG.md",
            "ui-surface-design/SKILL.md",
            "ui-surface-design/SOURCE.md",
            "ui-surface-design/VERSION",
            "ui-surface-design/evals/activation-scenarios.json",
            "ui-surface-design/references/ui-surface-design-contract.md",
            "ui-surface-design/tests/test_specialist_contract.py",
            "video-transcript/CHANGELOG.md",
            "video-transcript/SKILL.md",
            "video-transcript/SOURCE.md",
            "video-transcript/VERSION",
            "video-transcript/references/browser-fallback.md",
            "video-transcript/references/cli.md",
            "video-transcript/requirements.txt",
            "video-transcript/scripts/video_transcript.py",
            "video-transcript/tests/test_video_transcript.py",
        )})
        self.assertEqual(len(metadata), 86)
        self.assertEqual(sum(entry[3] != "identity" for entry in projection.INVENTORY), 68)

    def test_all_86_canonical_sources_match_exact_pinned_digests(self):
        for skill, source_digest, projected_digest, _transform in projection.INVENTORY:
            path = SKILLS / skill / "agents" / "openai.yaml"
            data = path.read_bytes()
            with self.subTest(skill=skill):
                self.assertEqual(sha(data), source_digest)
                projected = projection.project_bytes(data, skill=skill)
                self.assertEqual(sha(projected), projected_digest)
                self.assertEqual(projection.project_bytes(projected, skill=skill), projected)

    def test_manifest_digest_mismatch_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            changed = Path(directory) / "manifest.json"
            changed.write_bytes(MANIFEST_PATH.read_bytes() + b" ")
            with patch.object(projection, "MANIFEST_PATH", changed):
                with self.assertRaises(projection.ProjectionError):
                    projection._load_inventory()

    def test_existing_deep_research_projector_remains_pinned(self):
        from scripts.project_deep_research_native_metadata import (
            PROJECTED_SHA256, SOURCE_SHA256, project_bytes,
        )
        source = (SKILLS / "deep-research-suite/agents/openai.yaml").read_bytes()
        self.assertEqual(sha(source), SOURCE_SHA256)
        self.assertEqual(sha(project_bytes(source)), PROJECTED_SHA256)

    def test_release_package_policy_includes_projection_sources(self):
        from scripts import package_policy
        for path in (
            ROOT / "scripts/project_codex_skill_metadata.py",
            MANIFEST_PATH,
            ROOT / "tests/test_project_codex_skill_metadata.py",
            ROOT / "docs/runtime/CODEX-METADATA-PROJECTION.md",
        ):
            with self.subTest(path=path.relative_to(ROOT).as_posix()):
                self.assertTrue(package_policy.include(path, ROOT))


class TransformTests(unittest.TestCase):
    def test_chat_to_chatgpt_changes_only_the_pinned_chat_item(self):
        skill = "api-resource-security"
        source = (SKILLS / skill / "agents/openai.yaml").read_bytes()
        expected = source.replace(b"  - CHAT\n", b"  - CHATGPT\n", 1)
        self.assertEqual(projection.project_bytes(source, skill=skill), expected)
        self.assertIn(b"allow_implicit_invocation: true", expected)

    def test_api_is_omitted_without_losing_canonical_api_intent(self):
        skill = "adaptive-workflow-orchestration"
        source = (SKILLS / skill / "agents/openai.yaml").read_bytes()
        expected = source.replace(b"  - api\n", b"", 1)
        self.assertEqual(projection.project_bytes(source, skill=skill), expected)
        self.assertIn(b"api", source)
        self.assertNotIn(b"api", expected)
        self.assertIn(b"codex", expected)

    def test_identity_metadata_is_byte_identical(self):
        skill = "agent-design"
        source = (SKILLS / skill / "agents/openai.yaml").read_bytes()
        self.assertEqual(projection.project_bytes(source, skill=skill), source)

    def test_unknown_and_wrong_digest_inputs_fail_closed(self):
        source = (SKILLS / "api-resource-security/agents/openai.yaml").read_bytes()
        for invalid in (source + b" ", b"unknown metadata", b"x" * (projection.MAX_INPUT_BYTES + 1)):
            with self.subTest(size=len(invalid)):
                with self.assertRaises(projection.ProjectionError):
                    projection.project_bytes(invalid)
        with self.assertRaises(projection.ProjectionError):
            projection.project_bytes(source, skill="wrong-skill")

    def test_existing_byte_transform_preserves_crlf_and_quote_style(self):
        source = b"policy:\r\n  products:\r\n    - 'CHAT'\r\n    - CODEX\r\n"
        expected = source.replace(b"'CHAT'", b"'CHATGPT'")
        self.assertEqual(projection._transform_source_bytes(source, "chat_to_chatgpt"), expected)


class NativePolicyNegativeTests(unittest.TestCase):
    def test_api_only_cannot_become_unrestricted_empty_products(self):
        data = b"policy:\n  products:\n  - api\n  allow_implicit_invocation: false\n"
        with self.assertRaises(projection.ProjectionError):
            projection._transform_source_bytes(data, "omit_api")

    def test_explicit_only_policy_and_other_metadata_are_byte_preserved(self):
        data = b"interface:\n  display_name: Exact\npolicy:\n  products:\n  - CHAT\n  - CODEX\n  allow_implicit_invocation: false\n"
        self.assertEqual(projection._transform_source_bytes(data, "chat_to_chatgpt"),
                         data.replace(b"  - CHAT\n", b"  - CHATGPT\n"))

class MaterializationTests(unittest.TestCase):
    def test_generated_skill_artifacts_do_not_relax_catalog_count(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            clone = root / "clone"
            shutil.copytree(SKILLS, clone / "skills")
            (clone / "skills/api-resource-security/test-generated.tmp").write_bytes(b"synthetic extra")
            output = root / "out"
            with self.assertRaises(projection.ProjectionError):
                projection.materialize_catalog(str(clone), str(output))
            self.assertFalse(output.exists())

    def test_nonmetadata_drift_rejected_before_output_creation(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            clone = root / "clone"
            shutil.copytree(SKILLS, clone / "skills")
            changed = clone / "skills/api-resource-security/SKILL.md"
            changed.write_bytes(changed.read_bytes() + b"\nsynthetic drift\n")
            output = root / "out"
            with self.assertRaises(projection.ProjectionError):
                projection.materialize_catalog(str(clone), str(output))
            self.assertFalse(output.exists())

    def test_materializes_full_catalog_only_under_fresh_output_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory)
            output = parent / "codex-stage"
            skills, files = projection.materialize_catalog(str(ROOT), str(output))
            self.assertEqual((skills, files), (96, 2884))
            self.assertEqual(len([p for p in (output / "skills").iterdir() if p.is_dir()]), 96)
            self.assertEqual(len([p for p in (output / "skills").rglob("*") if p.is_file()]), 2884)
            self.assertEqual(
                (output / "skills/api-resource-security/agents/openai.yaml").read_bytes(),
                projection.project_bytes((SKILLS / "api-resource-security/agents/openai.yaml").read_bytes()),
            )
            self.assertEqual(
                (output / "skills/deep-research-suite/agents/openai.yaml").read_bytes(),
                projection.project_bytes(
                    (SKILLS / "deep-research-suite/agents/openai.yaml").read_bytes(),
                    skill="deep-research-suite",
                ),
            )
            changed_metadata = 0
            for source_file in SKILLS.rglob("*"):
                if not source_file.is_file():
                    continue
                relative = source_file.relative_to(ROOT)
                projected_file = output / relative
                source_bytes = source_file.read_bytes()
                projected_bytes = projected_file.read_bytes()
                if relative.parts[-2:] == ("agents", "openai.yaml"):
                    changed_metadata += source_bytes != projected_bytes
                else:
                    self.assertEqual(projected_bytes, source_bytes, relative.as_posix())
            self.assertEqual(changed_metadata, 68)

    def test_materializer_rejects_existing_or_nested_output(self):
        with tempfile.TemporaryDirectory() as directory:
            existing = Path(directory) / "existing"
            existing.mkdir()
            for output in (existing, ROOT / "projection-inside-source"):
                with self.subTest(output=str(output)):
                    with self.assertRaises(projection.ProjectionError):
                        projection.materialize_catalog(str(ROOT), str(output))

    def test_materializer_rejects_symlink_output_parent(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory)
            real = parent / "real"
            real.mkdir()
            linked = parent / "linked"
            linked.symlink_to(real, target_is_directory=True)
            with self.assertRaises(projection.ProjectionError):
                projection.materialize_catalog(str(ROOT), str(linked / "stage"))

    def test_materializer_rejects_catalog_drift_before_creating_output(self):
        with tempfile.TemporaryDirectory() as directory:
            clone = Path(directory) / "source"
            shutil.copytree(ROOT / "skills", clone / "skills")
            changed = clone / "skills/api-resource-security/agents/openai.yaml"
            changed.write_bytes(changed.read_bytes() + b" ")
            output = Path(directory) / "stage"
            with self.assertRaises(projection.ProjectionError):
                projection.materialize_catalog(str(clone), str(output))
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
