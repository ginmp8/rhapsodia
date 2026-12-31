import os
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/collect.py"
DAY = ("--day", "2025-03-01", "--zone", "America/New_York")


class History(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "hidden@example.org")
        self.root = self.commit("private text")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo).decode().strip()

    def commit(self, value=None):
        if value:
            (self.repo / "file").write_text(value)
            self.git("add", "file")
        subprocess.check_call(["git", "commit", "-qm", "hidden@example.org", "--allow-empty"],
                              cwd=self.repo, env={"PATH": os.environ["PATH"],
                              "GIT_COMMITTER_DATE": "2025-03-01T05:00:00Z"})
        return self.git("rev-parse", "HEAD")

    def collect(self, *args, invalid=False):
        p = subprocess.run([sys.executable, "-B", SCRIPT, "--repo", self.repo, *args],
                           capture_output=True)
        self.assertEqual(p.returncode, 2 if invalid else 0, p.stderr)
        self.assertNotIn(b"hidden@", p.stdout + p.stderr)
        self.assertNotIn(b"private text", p.stdout)
        return json.loads(p.stdout)

    def test_day_window_and_limit(self):
        self.commit()
        self.commit("private  text")
        result = self.collect(*DAY)
        self.assertEqual(result, self.collect(*DAY))
        self.assertCountEqual([c["delta"] for c in result["commits"]],
                              ["changed", "empty", "whitespace-candidate"])
        self.assertTrue(self.collect(*DAY, "--max-commits", "1")["truncated"])
        self.assertFalse(self.collect("--start", "2025-03-01T04:00:00Z",
                                      "--end", "2025-03-01T05:00:00Z")["commits"])

    def test_multihop(self):
        self.git("checkout", "-qb", "stage")
        self.git("checkout", "-qb", "topic")
        sha = self.commit("new")
        for branch, source in [("stage", "topic"), ("main", "stage")]:
            self.git("checkout", "-q", branch)
            self.git("merge", "--no-ff", "-qm", "merge", source)
        row = self.collect("--sha", sha, "--ref", "refs/heads/main")["commits"][0]
        self.assertEqual(len(row["path"]), 3)
        for parent, hop in zip(row["path"], row["hops"]):
            self.assertIn(parent, hop["parents"])
            self.assertEqual(len(hop["parents"]), 2)
        self.assertEqual(row["path"][0], sha)
        self.assertEqual(row["path"][-1], self.git("rev-parse", "HEAD"))

    def test_shallow_and_invalid(self):
        self.commit()
        clone = self.repo / "clone"
        self.git("clone", "-q", "--depth=1", self.repo.as_uri(), str(clone))
        self.repo = clone
        data = self.collect(*DAY)
        self.assertTrue(data["shallow"])
        self.assertEqual(data["commits"][0]["delta"], "unknown")
        for args in [("--sha", "HEAD"), (*DAY, "--ref", "refs/heads/main~1"),
                     (*DAY, "--as-of", "2025-01-01"), (*DAY, "--sha", self.root)]:
            self.collect(*args, invalid=True)

    def test_held_out_equal_tree_without_ancestry(self):
        self.git("checkout", "-qb", "work")
        self.commit("intermediate")
        sha = self.commit("combined")
        self.git("checkout", "-q", "main")
        self.git("merge", "--squash", "work")
        self.commit()
        result = self.collect("--sha", sha, "--ref", "refs/heads/main")
        self.assertEqual(result["ancestry"], "no")
        self.assertFalse(result["commits"])

    def test_rebase_and_squash_patch_candidates(self):
        # Rewritten object identity is not the same thing as a different contribution.
        self.git("checkout", "-qb", "topic")
        original = self.commit("feature")
        self.git("checkout", "-q", "main")
        (self.repo / "unrelated").write_text("base addition")
        self.git("add", "unrelated")
        self.git("commit", "-qm", "advance base")
        main_tip = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", "topic")
        self.git("rebase", "main")
        rebased = self.git("rev-parse", "HEAD")
        self.assertNotEqual(original, rebased)
        def patch(a, b):
            data = subprocess.check_output(["git", "diff", "--no-ext-diff", "--no-textconv", a, b, "--"], cwd=self.repo)
            return subprocess.check_output(["git", "patch-id", "--stable"], input=data, cwd=self.repo).split()[0]
        self.assertEqual(patch(self.root, original), patch(main_tip, rebased))
        self.assertEqual(self.collect("--sha", original, "--ref", "refs/heads/topic")["ancestry"], "no")
        self.git("checkout", "-q", "main")
        self.git("merge", "--ff-only", "topic")
        self.assertEqual(self.collect("--sha", rebased, "--ref", "refs/heads/main")["ancestry"], "yes")
        self.git("checkout", "-qb", "multi")
        self.commit("intermediate")
        end = self.commit("complete")
        self.git("checkout", "-q", "main")
        self.git("merge", "--squash", "multi")
        squashed = self.commit()
        self.assertNotEqual(end, squashed)
        self.assertEqual(patch(rebased, end), patch(rebased, squashed))
        self.assertEqual(self.collect("--sha", end, "--ref", "refs/heads/main")["ancestry"], "no")

    def test_cutoff_replace_and_scope(self):
        sha = self.commit("new")
        self.git("replace", sha, self.root)
        before = self.git("show-ref")
        row = self.collect("--sha", sha, "--as-of", "2025-03-01T00:00:00-05:00")
        self.assertEqual(row["commits"][0]["parents"], [self.root])
        self.assertTrue(self.collect("--sha", sha, "--as-of",
                                     "2025-03-01T04:59:59Z")["excluded_by_cutoff"])
        limited = self.collect("--sha", self.root, "--ref", "refs/heads/main",
                               "--max-commits", "1")
        self.assertEqual(limited["ancestry"], "unknown")
        self.assertEqual(before, self.git("show-ref"))

    def test_dst_and_missing_object(self):
        result = self.collect("--day", "2025-03-09", "--zone", "America/New_York")
        self.assertEqual(result["start"], "2025-03-09 05:00:00+00:00")
        self.assertEqual(result["end"], "2025-03-10 04:00:00+00:00")
        self.collect("--sha", "f" * 40, invalid=True)


class Pagination(unittest.TestCase):
    def test_bounds_repeat_and_deduplication(self):
        import runpy
        pages = runpy.run_path(str(SCRIPT.with_name("pages.py")))["collect_pages"]
        batch = [{"id": "run-1/attempt-1"}]
        source = {None: (batch, "next"), "next": (batch, None)}
        self.assertEqual(pages(source.__getitem__, 1)["coverage"], "truncated")
        result = pages(source.__getitem__)
        self.assertEqual(result["coverage"], "complete")
        self.assertEqual(result["rows"], batch)
        repeated = pages(lambda cursor: (batch, "again"))
        self.assertEqual(repeated["pages"], 2)
        self.assertEqual(repeated["coverage"], "truncated")
