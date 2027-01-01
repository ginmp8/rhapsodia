import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

try:
    import fcntl
except ImportError:
    fcntl = None

COOPERATIVE_PROMOTION_SUPPORTED = sys.platform == "linux" and fcntl is not None
COOPERATIVE_PROMOTION_REQUIRED = "cooperative promotion requires Linux and fcntl"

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

    @unittest.skipUnless(COOPERATIVE_PROMOTION_SUPPORTED, COOPERATIVE_PROMOTION_REQUIRED)
    def test_promote_verified_pair_exchange_and_rollback(self):
        import errno

        probe_a = self.parent / "probe-a"
        probe_b = self.parent / "probe-b"
        probe_a.mkdir()
        probe_b.mkdir()
        try:
            dist._exchange_directories(probe_a, probe_b)
        except OSError as error:
            if error.errno in (errno.ENOSYS, errno.EOPNOTSUPP):
                self.skipTest(f"renameat2 is unavailable: {error}")
            raise

        def make_tree(name, payload):
            root = self.parent / name
            root.mkdir()
            manifest = dist.encode({"version": "0.21.0",
                                    "sha256": {"payload.txt": dist.digest(payload)}})
            (root / "payload.txt").write_bytes(payload)
            (root / "manifest.json").write_bytes(manifest)
            return manifest, dist.digest(manifest)

        active_manifest, active_digest = make_tree("active", b"active payload")
        staged_manifest, staged_digest = make_tree("staged", b"staged payload")

        dist._promote_verified_pair(
            self.parent, "active", "staged", active_digest, staged_digest)
        self.assertEqual((self.parent / "active/payload.txt").read_bytes(), b"staged payload")
        self.assertEqual((self.parent / "active/manifest.json").read_bytes(), staged_manifest)
        self.assertEqual((self.parent / "staged/payload.txt").read_bytes(), b"active payload")
        self.assertEqual((self.parent / "staged/manifest.json").read_bytes(), active_manifest)

        dist._promote_verified_pair(
            self.parent, "active", "staged", staged_digest, active_digest)
        self.assertEqual((self.parent / "active/payload.txt").read_bytes(), b"active payload")
        self.assertEqual((self.parent / "active/manifest.json").read_bytes(), active_manifest)
        self.assertEqual((self.parent / "staged/payload.txt").read_bytes(), b"staged payload")
        self.assertEqual((self.parent / "staged/manifest.json").read_bytes(), staged_manifest)

    @unittest.skipUnless(COOPERATIVE_PROMOTION_SUPPORTED, COOPERATIVE_PROMOTION_REQUIRED)
    def test_promote_verified_pair_rejects_stale_digests(self):
        def make_tree(name, payload):
            root = self.parent / name
            root.mkdir()
            manifest = dist.encode({"version": "0.21.0",
                                    "sha256": {"payload.txt": dist.digest(payload)}})
            (root / "payload.txt").write_bytes(payload)
            (root / "manifest.json").write_bytes(manifest)
            return manifest, dist.digest(manifest)

        active_manifest, active_digest = make_tree("active", b"active payload")
        staged_manifest, staged_digest = make_tree("staged", b"staged payload")
        stale = dist.digest(b"stale manifest")
        for active_hash, staged_hash in (
            (stale, staged_digest),
            (active_digest, stale),
        ):
            with self.subTest(active=active_hash, staged=staged_hash):
                with self.assertRaises(ValueError):
                    dist._promote_verified_pair(
                        self.parent, "active", "staged", active_hash, staged_hash)
                self.assertEqual((self.parent / "active/payload.txt").read_bytes(), b"active payload")
                self.assertEqual((self.parent / "active/manifest.json").read_bytes(), active_manifest)
                self.assertEqual((self.parent / "staged/payload.txt").read_bytes(), b"staged payload")
                self.assertEqual((self.parent / "staged/manifest.json").read_bytes(), staged_manifest)

    @unittest.skipUnless(COOPERATIVE_PROMOTION_SUPPORTED, COOPERATIVE_PROMOTION_REQUIRED)
    def test_promote_verified_pair_rejects_tampered_or_incomplete_trees_before_swap(self):
        def make_tree(parent, name, payload):
            root = parent / name
            root.mkdir()
            manifest = dist.encode({"version": "0.21.0",
                                    "sha256": {"payload.txt": dist.digest(payload)}})
            (root / "payload.txt").write_bytes(payload)
            (root / "manifest.json").write_bytes(manifest)
            return manifest

        for tree_name in ("active", "staged"):
            for problem in ("tampered", "extra", "missing", "symlink"):
                with self.subTest(tree=tree_name, problem=problem):
                    parent = self.parent / f"{tree_name}-{problem}"
                    parent.mkdir(mode=0o700)
                    active_manifest = make_tree(parent, "active", b"active payload")
                    staged_manifest = make_tree(parent, "staged", b"staged payload")
                    active_digest = dist.digest(active_manifest)
                    staged_digest = dist.digest(staged_manifest)
                    root = parent / tree_name
                    other_name = "staged" if tree_name == "active" else "active"
                    payloads = {"active": b"active payload", "staged": b"staged payload"}
                    if problem == "tampered":
                        (root / "payload.txt").write_bytes(b"tampered payload")
                    elif problem == "extra":
                        (root / "extra.txt").write_bytes(b"extra")
                    elif problem == "missing":
                        (root / "payload.txt").unlink()
                    else:
                        target = parent / "link-target"
                        target.write_bytes(payloads[tree_name])
                        (root / "payload.txt").unlink()
                        (root / "payload.txt").symlink_to(target)

                    with patch.object(dist, "_exchange_directories") as exchange:
                        with self.assertRaises(ValueError):
                            dist._promote_verified_pair(
                                parent, "active", "staged", active_digest, staged_digest)
                        exchange.assert_not_called()

                    self.assertEqual((parent / "active/manifest.json").read_bytes(), active_manifest)
                    self.assertEqual((parent / "staged/manifest.json").read_bytes(), staged_manifest)
                    self.assertEqual((parent / other_name / "payload.txt").read_bytes(),
                                     payloads[other_name])
                    if problem == "tampered":
                        self.assertEqual((root / "payload.txt").read_bytes(), b"tampered payload")
                    elif problem == "extra":
                        self.assertEqual((root / "payload.txt").read_bytes(), payloads[tree_name])
                        self.assertEqual((root / "extra.txt").read_bytes(), b"extra")
                    elif problem == "missing":
                        self.assertFalse((root / "payload.txt").exists())
                    else:
                        self.assertTrue((root / "payload.txt").is_symlink())
                        self.assertEqual((root / "payload.txt").read_bytes(), payloads[tree_name])

    @unittest.skipUnless(COOPERATIVE_PROMOTION_SUPPORTED, COOPERATIVE_PROMOTION_REQUIRED)
    def test_promote_verified_pair_lock_and_exchange_failure_leave_trees_unchanged(self):
        def make_tree(name, payload):
            root = self.parent / name
            root.mkdir()
            manifest = dist.encode({"version": "0.21.0",
                                    "sha256": {"payload.txt": dist.digest(payload)}})
            (root / "payload.txt").write_bytes(payload)
            (root / "manifest.json").write_bytes(manifest)
            return manifest, dist.digest(manifest)

        active_manifest, active_digest = make_tree("active", b"active payload")
        staged_manifest, staged_digest = make_tree("staged", b"staged payload")

        def assert_unchanged():
            self.assertEqual((self.parent / "active/payload.txt").read_bytes(), b"active payload")
            self.assertEqual((self.parent / "active/manifest.json").read_bytes(), active_manifest)
            self.assertEqual((self.parent / "staged/payload.txt").read_bytes(), b"staged payload")
            self.assertEqual((self.parent / "staged/manifest.json").read_bytes(), staged_manifest)

        with (self.parent / ".promote.lock").open("a+b") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                with self.assertRaises(OSError):
                    dist._promote_verified_pair(
                        self.parent, "active", "staged", active_digest, staged_digest)
            finally:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
        assert_unchanged()

        with patch.object(dist, "_exchange_directories",
                          side_effect=OSError("injected exchange failure")) as exchange:
            with self.assertRaises(OSError):
                dist._promote_verified_pair(
                    self.parent, "active", "staged", active_digest, staged_digest)
            exchange.assert_called_once()
        assert_unchanged()

    def test_promote_verified_pair_without_fcntl_reports_enosys(self):
        import errno

        with patch.dict(sys.modules, {"fcntl": None}):
            with self.assertRaises(OSError) as caught:
                dist._promote_verified_pair(
                    self.parent, "active", "staged", "0" * 64, "0" * 64)
        self.assertEqual(caught.exception.errno, errno.ENOSYS)

    def test_verify_manifest_tree_rejects_strict_malformed_manifests(self):
        payload_hash = dist.digest(b"payload")
        malformed = {
            "duplicate JSON key": (
                b'{"version":"0.21.0","version":"0.21.0","sha256":'
                b'{"payload.txt":"' + payload_hash.encode() + b'"}}',
                "manifest.json is not strict JSON",
            ),
            "leading zero version": (
                dist.encode({
                    "version": "01.2.3",
                    "sha256": {"payload.txt": payload_hash},
                }),
                "manifest.json has invalid version",
            ),
            "Unicode version": (
                dist.encode({
                    "version": "\u0661.\u0662.\u0663",
                    "sha256": {"payload.txt": payload_hash},
                }),
                "manifest.json has invalid version",
            ),
            "noncanonical alias": (
                dist.encode({
                    "version": "0.21.0",
                    "sha256": {"./payload.txt": payload_hash},
                }),
                "unsafe or hidden path: ./payload.txt",
            ),
            "casefold collision": (
                dist.encode({
                    "version": "0.21.0",
                    "sha256": {"Payload.txt": payload_hash, "payload.txt": payload_hash},
                }),
                "manifest.json contains casefold path collision",
            ),
            "file-directory conflict": (
                dist.encode({
                    "version": "0.21.0",
                    "sha256": {
                        "payload.txt": payload_hash,
                        "payload.txt/child": payload_hash,
                    },
                }),
                "manifest.json path conflicts with directory",
            ),
        }

        def snapshot(root):
            return {
                path.relative_to(root).as_posix():
                    None if path.is_dir() else path.read_bytes()
                for path in root.rglob("*")
            }

        for index, (case, (manifest, error_message)) in enumerate(malformed.items()):
            with self.subTest(case=case):
                root = self.parent / f"malformed-{index}"
                root.mkdir()
                (root / "payload.txt").write_bytes(b"payload")
                (root / "manifest.json").write_bytes(manifest)
                before = snapshot(root)
                with self.assertRaisesRegex(ValueError, f"^{re.escape(error_message)}$"):
                    dist._verify_manifest_tree(root, dist.digest(manifest))
                self.assertEqual(snapshot(root), before)
