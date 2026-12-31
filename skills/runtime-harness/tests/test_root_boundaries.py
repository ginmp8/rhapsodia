"""Filesystem boundary checks using only disposable directories."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from runtime_core.common import RuntimeFault, confined
from runtime_core.environment import root_stamps, selected_roots
from runtime_core.query import resolve
from runtime_core.store import Store


class RootBoundaries(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.workspace = self.base / "workspace"
        self.workspace.mkdir()
        self.external = self.base / "installed" / "skills"
        (self.external / "demo").mkdir(parents=True)
        (self.external / "demo/SKILL.md").write_text("# Demo", encoding="utf-8")
        self.store = Store(self.workspace)

    def link(self, path, target):
        try:
            path.symlink_to(target, target_is_directory=True)
        except (NotImplementedError, OSError) as exc:
            self.skipTest(str(exc))

    def test_link_as_approved_root(self):
        alias = self.workspace / "alias"
        self.link(alias, self.external)
        with self.assertRaises(RuntimeFault) as fault:
            confined(alias, "demo/SKILL.md")
        self.assertEqual(fault.exception.code, "UNSAFE_PATH")

    def test_state_redirect_after_init(self):
        self.store.initialize()
        moved = self.base / "moved"
        self.store.root.rename(moved)
        self.link(self.store.root, moved)
        with self.assertRaises(RuntimeFault) as fault:
            self.store.current()
        self.assertEqual(fault.exception.code, "UNSAFE_PATH")

    def test_auto_external(self):
        self.link(self.workspace / ".agents", self.external.parent)
        with self.assertRaises(RuntimeFault):
            self.store.initialize()
        self.assertFalse(self.store.root.exists())

    def test_auto_internal_empty_list(self):
        local = self.workspace / "local"
        (local / "skills").mkdir(parents=True)
        self.link(self.workspace / ".cursor", local)
        with self.assertRaises(RuntimeFault):
            selected_roots(self.workspace, [])

    def redirect_catalog(self):
        self.store.initialize([self.external])
        snapshot = self.store.current()[1]
        moved = self.base / "moved"
        self.external.parent.rename(moved)
        self.link(self.external.parent, moved)
        return snapshot

    def test_inventory(self):
        self.redirect_catalog()
        with self.assertRaises(RuntimeFault):
            root_stamps([self.external])

    def test_saved_roots(self):
        self.redirect_catalog()
        with self.assertRaises(RuntimeFault):
            self.store.initialize()

    def test_refresh_saved_roots(self):
        self.redirect_catalog()
        with self.assertRaises(RuntimeFault):
            self.store.initialize(refresh=True)

    def test_absent_roots_reuse_approval(self):
        self.store.initialize([self.external])
        (self.workspace / "skills").mkdir()
        for roots in (None, []):
            self.store.initialize(roots)
            self.assertEqual(self.store.current()[1]["skill_roots"], [str(self.external)])

    def test_resolution(self):
        snapshot = self.redirect_catalog()
        with self.assertRaises(RuntimeFault):
            resolve(snapshot, "skill://demo")

    def test_external_and_missing_state(self):
        self.assertFalse(self.store.root.exists())
        self.store.initialize([self.external, self.external])
        self.store.initialize()
        snapshot = self.store.current()[1]
        self.assertEqual(snapshot["skill_roots"], [str(self.external)])
        self.assertEqual(resolve(snapshot, "skill://demo")["status"], "available")

    def test_known_directory(self):
        local = self.workspace / ".agents/skills"
        local.mkdir(parents=True)
        for roots in (None, []):
            self.assertEqual(selected_roots(self.workspace, roots), [local])
