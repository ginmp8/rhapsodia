import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_skill_distribution as dist
import package_skill
sys.path.pop(0)


class DistributionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.parent = Path(tmp.name)
        self.output = self.parent / "first"

    def test_reproducible_catalog_manifest_and_package_parity(self):
        checksum = dist.run("build", self.output)
        second = self.parent / "second"
        self.assertEqual(checksum, dist.run("build", second))
        self.assertEqual(checksum, dist.run("verify", second))
        manifest = json.loads((self.output / "manifest.json").read_bytes())
        catalog = json.loads((ROOT / "marketplace/catalog.json").read_bytes())
        self.assertEqual(manifest["version"], catalog["marketplace"]["version"])
        skills = json.loads((self.output / "skills/index.json").read_bytes())["skills"]
        registry = dist.skill_licenses.registry(ROOT)
        self.assertEqual([s["name"] for s in skills], [s["name"] for s in registry["skills"]])
        expected = {"skills/index.json"}
        for skill in skills:
            name = skill["name"]
            self.assertTrue(skill["version"].startswith(manifest["version"] + "-"))
            self.assertIn("LICENSE", skill["files"])
            self.assertIn("SKILL.md", skill["files"])
            expected.update(f"skills/{name}/{file}" for file in skill["files"])
        self.assertEqual(set(manifest["sha256"]), expected)
        for path, sha in manifest["sha256"].items():
            self.assertEqual(hashlib.sha256((self.output / path).read_bytes()).hexdigest(), sha)
        for name in ("code-review", "grill-me", "premortem-analysis", "runtime-harness"):
            archive = self.parent / "sample.zip"
            package_skill.build(name, archive)
            with ZipFile(archive) as package:
                self.assertEqual(set(package.namelist()), {
                    p[len("skills/"):] for p in expected if p.startswith(f"skills/{name}/")})
                for path in package.namelist():
                    self.assertEqual(package.read(path), (self.output / "skills" / path).read_bytes())

    def test_verify_rejects_changes_and_links(self):
        tree = {"skills/example/SKILL.md": b"original", "manifest.json": b"manifest"}
        with patch.object(dist, "project", return_value=tree):
            dist.run("build", self.output)
            file = self.output / "skills/example/SKILL.md"
            file.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                dist.run("verify", self.output)
            file.unlink()
            with self.assertRaises(ValueError):
                dist.run("verify", self.output)
            target = self.parent / "copy"
            target.write_bytes(b"original")
            file.symlink_to(target)
            with self.assertRaises(ValueError):
                dist.run("verify", self.output)
            file.unlink()
            file.write_bytes(target.read_bytes())
            (self.output / "extra").mkdir()
            with self.assertRaises(ValueError):
                dist.run("verify", self.output)

    def test_unsafe_destination_and_atomic_no_replace(self):
        self.output.mkdir()
        link = self.parent / "link"
        link.symlink_to(self.output)
        unsafe = self.parent / "unsafe"
        unsafe.mkdir()
        unsafe.chmod(0o777)
        for path in (ROOT / "output", ROOT / "skills/example/out", self.output,
                     link, link / "out", unsafe / "out", self.output / "../out"):
            with self.subTest(path=path), self.assertRaises((ValueError, FileExistsError)):
                dist.run("build", path)
        with self.assertRaises(FileExistsError):
            dist.publish(unsafe, self.output)
        self.assertTrue(unsafe.exists())

    def test_unsafe_paths(self):
        dist.validate("console/com10.txt")
        for path in ("con", "PRN.txt", "a/Aux/b", "NUL.tar.gz", "com1", "Lpt9.md",
                     "../escape", "a/../b", "/abs", "a//b", "a\\b", ".hidden",
                     "a/.hidden/b", "a/%2e%2e", "https://example.org", "file?query"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                dist.validate(path)

    def test_dirty_release_sources(self):
        repo = self.parent / "repo"
        repo.mkdir()

        def git(*args):
            subprocess.run(["git", *args], cwd=repo, check=True)

        git("init", "-q")
        for path in ("skills/a/SKILL.md", "licenses/notice", "LICENSE", "marketplace/catalog.json"):
            source = repo / path
            source.parent.mkdir(parents=True, exist_ok=True)
            source.write_text("changed")
            for flags in (["-N"], []):
                git("add", *flags, path)
                with patch.object(dist, "ROOT", repo), patch.object(dist, "project") as project:
                    for command in ("build", "verify"):
                        with self.assertRaisesRegex(ValueError, "must be clean"):
                            dist.run(command, self.output)
                    project.assert_not_called()
            git("rm", "-q", "--cached", path)

    def test_content_version_and_source_boundaries(self):
        # Exercise policy on a small working tree without editing repository skills.
        registry = {"skills": [{"name": name, "notices": []} for name in ("one", "two")]}
        sources = {"skills/one/SKILL.md": "one", "skills/two/SKILL.md": "two",
                   "licenses/skill-assets.json": json.dumps(registry),
                   "marketplace/catalog.json": "{}", "LICENSE": "license"}
        for path, data in sources.items():
            file = self.parent / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(data)
        package = self.parent / "skills/one"
        (package / "local.log").write_text("untracked")
        listing = ("\0".join(sources) + "\0").encode()

        def versions():
            tree = dist.project()
            self.assertNotIn("skills/one/local.log", tree)
            return [s["version"] for s in json.loads(tree["skills/index.json"])["skills"]]

        with patch.object(dist, "ROOT", self.parent), \
             patch.object(dist.subprocess, "check_output", return_value=listing), \
             patch.object(dist.skill_licenses, "registry", return_value=registry):
            before = versions()
            (package / "SKILL.md").write_text("changed")
            after = versions()
            self.assertNotEqual(before[0], after[0])
            self.assertEqual(before[1], after[1])
            (package / ".hidden").touch()
            with self.assertRaises(ValueError):
                versions()
            (package / ".hidden").unlink()
            (package / "link").symlink_to(self.parent)
            with self.assertRaises(ValueError):
                versions()
            (package / "link").unlink()
            with patch.object(dist.skill_licenses, "restore", return_value={"skill.md": b""}):
                with self.assertRaises(ValueError):
                    versions()
