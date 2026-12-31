import base64
import hashlib
import io
import json
import unittest
import zipfile
from unittest.mock import Mock

from scripts import stable_publisher as p

SHA = "a" * 40
OLD = "b" * 40
V = "1.10.0"
NOTES = b"$(touch BAD)\n`id`\n${{ secrets.X }}\n"
DATA = b"tested"
NAME = "rhapsodia-" + V + ".zip"


def catalog(v):
    return json.dumps(dict.fromkeys(("marketplace", "plugin"), {"version": v}))


class Admission(unittest.TestCase):
    def test_push(self):
        event = dict(ref="refs/heads/main", after=SHA, before=OLD, forced=False,
                     deleted=False, created=False, repository=dict(full_name=p.REPO, fork=False))
        self.assertEqual(p.push(event, "push", p.REPO, SHA), OLD)
        for patch in [dict(forced=True), dict(deleted=True), dict(before="0"*40),
                      dict(after=SHA.upper()), dict(ref="refs/heads/dev"),
                      dict(repository=dict(full_name=p.REPO, fork=True))]:
            with self.assertRaises(p.Hold):
                p.push(event | patch, "push", p.REPO, SHA)
        for kind in ("workflow_dispatch", "pull_request"):
            with self.assertRaises(p.Hold):
                p.push(event, kind, p.REPO, SHA)

    def test_versions(self):
        self.assertIsNone(p.change(catalog(V), catalog(V)))
        self.assertEqual(p.change(catalog("1.9.0"), catalog(V)), V)
        for bad in ("1.9.0", "01.20.0", "2.0.0-beta", "2.0.0+x", "2.0.00", "2.0"):
            with self.assertRaises(p.Hold):
                p.change(catalog(V), catalog(bad))

    def test_gate(self):
        run = dict(id=12, run_attempt=2, head_sha=SHA, head_branch="main", event="push",
                   head_repository=dict(full_name=p.REPO), path=".github/workflows/helix-release.yml",
                   status="completed", conclusion="success")
        self.assertEqual(p.gate(run, "helix-release.yml", SHA)["attempt"], 2)
        for patch in [dict(head_sha=OLD), dict(event="pull_request"), dict(status="queued"),
                      dict(conclusion="failure"), dict(conclusion=None), dict(path="other")]:
            with self.assertRaises(p.Hold):
                p.gate(run | patch, "helix-release.yml", SHA)

    def test_bundle(self):
        for notes in (None, b"", b"\xff", b"\0", b"x"*65537, b" \n"):
            with self.assertRaises(p.Hold):
                p.notes_text(notes)
        for names in [[NAME], ["wrong"], [NAME, "extra"]]:
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as z:
                for name in names:
                    z.writestr(name, DATA)
            if names == [NAME]:
                self.assertEqual(p.unpack(buf.getvalue(), NAME), DATA)
            else:
                with self.assertRaises(p.Hold):
                    p.unpack(buf.getvalue(), NAME)
        for key in ("attempt", "sha256"):
            with self.assertRaises(p.Hold):
                p.verify({key: 1}, {key: 2})


class Publication(unittest.TestCase):
    def setUp(self):
        self.api = Mock()
        self.api.state.return_value = ("done", 9)
        self.guard = Mock()

    def publish(self):
        p.publish(self.api, self.guard, SHA, V, NOTES, DATA)

    def test_repeat(self):
        self.publish()
        self.api.write.assert_not_called()

    def test_draft(self):
        self.api.write.return_value = dict(id=9, name=V, tag_name="v"+V, draft=False,
            body=NOTES.decode(), prerelease=False, assets=[dict(name=NAME, state="uploaded",
            size=len(DATA), digest="sha256:"+p.digest(DATA))])
        self.api.state.side_effect = [("draft", 9), ("done", 9)]
        self.publish()
        self.api.write.assert_called_once_with("PATCH", "/releases/9",
            dict(tag_name="v"+V, target_commitish=SHA, draft=False))

    def test_publish_binds_tag_and_target_to_prevent_drift(self):
        release = dict(id=9, name=V, tag_name="v"+V, target_commitish=SHA, draft=True,
                       body=NOTES.decode(), prerelease=False, assets=[dict(name=NAME,
                       state="uploaded", size=len(DATA), digest="sha256:"+p.digest(DATA))])

        def patch(method, path, body):
            release.update(body)
            if "tag_name" not in body or "target_commitish" not in body:
                release["tag_name"] = "untagged-9"
            return release.copy()

        self.api.state.side_effect = lambda *args: p.classify(SHA, release, *args)
        self.api.write.side_effect = patch
        self.publish()
        self.api.write.assert_called_once_with("PATCH", "/releases/9",
            dict(tag_name="v"+V, target_commitish=SHA, draft=False))
        self.assertEqual(self.guard.call_count, 2)

    def test_create_with_lost_responses(self):
        self.api.state.side_effect = [("new", None), ("tag", None), ("empty", 9),
                                      ("draft", 9), ("done", 9)]
        self.api.write.side_effect = [TimeoutError, TimeoutError, TimeoutError, TimeoutError]
        self.publish()
        calls = self.api.write.call_args_list
        self.assertEqual(len(calls), 4)
        self.assertEqual(calls[1].args[2]["body"], NOTES.decode())
        self.assertEqual(calls[2].args[2], DATA)

    def test_unexpected_release_id(self):
        self.api.state.side_effect = [("tag", None), ("empty", 9), ("draft", 9), ("done", 9)]
        self.api.write.return_value = dict(id=8, tag_name="v"+V, name=V, body=NOTES.decode(), draft=True, prerelease=False, target_commitish=SHA, assets=[])
        with self.assertRaises(p.Hold):
            self.publish()
        self.assertEqual(self.api.write.call_count, 1)

    def test_empty_recovery(self):
        draft = dict(id=9, tag_name="v"+V, name=V, body=NOTES.decode(), draft=True,
                     prerelease=False, target_commitish=SHA, assets=[])
        for patch in (dict(target_commitish="main"), dict(assets=[dict(name="other")])):
            with self.assertRaises(p.Hold):
                p.classify(SHA, draft | patch, SHA, V, NOTES, DATA)
        self.api.state.side_effect = [p.classify(SHA, draft, SHA, V, NOTES, DATA),
                                      ("draft", 9), ("done", 9)]
        self.api.write.side_effect = TimeoutError
        self.publish()
        self.assertEqual(self.api.write.call_count, 2)
        self.assertEqual(self.api.write.call_args_list[0].args, ("POST", "/releases/9/assets?name="+NAME, DATA))

    def test_wrong_upload_readback_id(self):
        self.api.state.side_effect = [("empty", 9), ("draft", 10)]
        self.api.write.side_effect = TimeoutError
        with self.assertRaises(p.Hold):
            self.publish()
        self.assertEqual(self.api.write.call_count, 1)

    def test_exact_create_responses(self):
        draft = dict(id=9, tag_name="v"+V, name=V, body=NOTES.decode(), draft=True,
                     prerelease=False, target_commitish=SHA, assets=[])
        asset = dict(id=27, name=NAME, state="uploaded", size=len(DATA), digest="sha256:"+p.digest(DATA))
        self.api.state.side_effect = [("new", None), ("tag", None), ("empty", 9),
                                      ("draft", 9), ("done", 9)]
        self.api.write.side_effect = [dict(ref="refs/tags/v"+V, object=dict(type="commit", sha=SHA)),
                                      draft, asset, draft | dict(draft=False, assets=[asset])]
        self.publish()
        self.assertEqual(self.api.write.call_args_list[1].args[2]["body"].encode(), NOTES)

    def test_stale_guard(self):
        self.guard.side_effect = p.Hold
        self.api.state.return_value = ("empty", 9)
        with self.assertRaises(p.Hold):
            self.publish()
        self.api.write.assert_not_called()

    def test_race(self):
        self.api.state.side_effect = [("new", None), p.Hold()]
        with self.assertRaises(p.Hold):
            self.publish()
        self.assertEqual(self.api.write.call_count, 1)

    def test_conflicts(self):
        release = dict(id=9, tag_name="v"+V, draft=False, prerelease=False,
                       name=V, body=NOTES.decode(), assets=[dict(name=NAME, state="uploaded",
                       size=len(DATA), digest="sha256:"+p.digest(DATA))])
        for tag, patch in [(OLD, {}), (SHA, dict(body="changed")), (SHA, dict(name="bad")),
                           (SHA, dict(assets=[])), (SHA, dict(assets=[release["assets"][0] | dict(digest="bad")]))]:
            with self.assertRaises(p.Hold):
                p.classify(tag, release | patch, SHA, V, NOTES, DATA)


class Handoff(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)/"stable"
        self.api = p.GitHub()
        self.api.request = Mock(side_effect=self.request)
        self.api.state = Mock(return_value=("done", 42))
        self.api.write = Mock()
        self.runs = [dict(id=i, run_attempt=1, head_sha=SHA, head_branch="main",
                          event="push", head_repository=dict(full_name=p.REPO),
                          path=".github/workflows/"+file, status="completed", conclusion="success")
                     for i, file in enumerate(p.GATES, 1)]
        self.item = dict(id=10, expired=False, name="rhapsodia-"+V,
                         workflow_run=dict(id=1, head_sha=SHA))
        self.tip = SHA
        self.current = V
        self.compare = {}
        self.data = DATA
        self.manifest = b"manifest"
        self.notes = NOTES
        self.enterContext(patch.object(p, "rebuild", return_value=DATA))
        self.enterContext(patch.dict(p.os.environ, RECEIPT=self.transfer("admit")))

    def request(self, path, archive=False):
        if path == f"/compare/{SHA}...{self.tip}":
            return dict(status="ahead", behind_by=0, ahead_by=1, total_commits=1,
                        base_commit=dict(sha=SHA), merge_base_commit=dict(sha=SHA),
                        commits=[dict(sha=self.tip)]) | self.compare
        if path == "/contents/marketplace/catalog.json?ref="+self.tip:
            raw = catalog(self.current).encode()
            blob = hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()
            return dict(type="file", encoding="base64", path="marketplace/catalog.json",
                        sha=blob, content=base64.b64encode(raw).decode())
        if path == "/git/ref/heads/main":
            return dict(ref="refs/heads/main", object=dict(type="commit", sha=self.tip))
        if path == "/actions/runs/1/artifacts":
            return dict(total_count=1, artifacts=[self.item])
        if path == "/actions/artifacts/10/zip" and archive:
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as z:
                z.writestr(NAME, self.data)
            return buf.getvalue()
        for i, file in enumerate(p.GATES):
            if path == f"/actions/workflows/{file}/runs?event=push&branch=main&head_sha={SHA}":
                return dict(total_count=1, workflow_runs=[self.runs[i]])
        self.fail(path)

    def transfer(self, mode):
        return p.transfer(self.api, mode, self.folder, OLD, SHA, V, self.notes, self.manifest, 4, 1)

    def test_exact(self):
        self.transfer("publish")
        self.api.state.assert_called_once_with(SHA, V, NOTES, DATA)
        self.api.write.assert_not_called()

    def blocked(self):
        with self.assertRaises(p.Hold):
            self.transfer("publish")
        self.api.write.assert_not_called()
        self.api.state.assert_not_called()

    def test_attempt_changed(self):
        self.runs[1]["run_attempt"] += 1
        self.blocked()

    def test_failed_rerun(self):
        self.runs[0].update(run_attempt=2, conclusion="failure")
        self.blocked()

    def test_pending_exhaustion(self):
        self.runs[1].update(status="queued")
        self.blocked()

    def test_changed_main(self):
        self.tip = "c"*40
        self.current = "2.0.0"
        self.blocked()

    def test_descendant(self):
        self.tip = "c"*40
        self.api.state.side_effect = [("new", None), ("tag", None), ("empty", 9),
                                      ("draft", 9), ("done", 9)]
        self.api.write.side_effect = TimeoutError
        self.transfer("publish")
        calls = self.api.write.call_args_list
        self.assertEqual(calls[0].args[2]["sha"], SHA)
        self.assertEqual(calls[1].args[2]["target_commitish"], SHA)

    def test_bad_compare(self):
        self.tip = "c"*40
        for self.compare in (dict(status="diverged"), dict(behind_by=1),
                             dict(merge_base_commit=dict(sha=OLD)), dict(base_commit=dict(sha=OLD)),
                             dict(commits=[dict(sha=OLD)])):
            self.blocked()

    def test_wrong_run(self):
        self.item["workflow_run"]["id"] = 2
        self.blocked()

    def test_changed_source(self):
        self.manifest += b"x"
        self.blocked()
        self.manifest = b"manifest"
        self.notes += b"x"
        self.blocked()

    def test_wrong_inner_zip(self):
        self.data += b"x"
        with self.assertRaises(p.Hold):
            self.transfer("admit")

    def test_changed_handoff(self):
        (self.folder/NAME).write_bytes(b"changed")
        self.blocked()
        (self.folder/NAME).write_bytes(DATA)
        path = self.folder/"receipt.json"
        doc = json.loads(path.read_bytes())
        doc["attempt"] = True
        path.write_bytes(p.canonical(doc))
        p.os.environ["RECEIPT"] = p.digest(path.read_bytes())
        self.blocked()

    def test_rerun_cannot_reuse_previous_upload(self):
        run = self.runs[0] | dict(run_attempt=2, run_started_at="2026-01-01T00:10:00Z",
                                  updated_at="2026-01-01T00:20:00Z")
        build = p.gate(run, p.GATES[0], SHA)
        for minute in ("09", "15"):
            self.item["created_at"] = f"2026-01-01T00:{minute}:00Z"
            self.api.request.side_effect = [dict(total_count=1, artifacts=[self.item]), run]
            if minute == "09":
                with self.assertRaises(p.Hold):
                    self.api.artifact(build, "rhapsodia-"+V)
            else:
                self.assertEqual(self.api.artifact(build, "rhapsodia-"+V), 10)

    def test_later_release(self):
        api = p.GitHub()
        api.request = Mock(side_effect=[[], [dict(tag_name="v2.0.0", prerelease=False)]])
        with self.assertRaises(p.Hold):
            api.state(SHA, V, NOTES, DATA)

    def test_changed_tag_before_finalize(self):
        api = p.GitHub()
        release = dict(id=9, tag_name="v"+V, draft=True, prerelease=False,
                       name=V, body=NOTES.decode(), assets=[dict(name=NAME, state="uploaded",
                       size=len(DATA), digest="sha256:"+p.digest(DATA))])
        ref = dict(ref="refs/tags/v"+V, object=dict(type="commit", sha=OLD))
        api.request = Mock(side_effect=[[ref], [release]])
        api.write = Mock()
        with self.assertRaises(p.Hold):
            p.publish(api, Mock(), SHA, V, NOTES, DATA)
        api.write.assert_not_called()


class EntryPoint(unittest.TestCase):
    def test_same_version_never_queries_tag(self):
        from unittest.mock import patch
        event = dict(ref="refs/heads/main", after=SHA, before=OLD, forced=False,
                     deleted=False, created=False, repository=dict(full_name=p.REPO, fork=False))
        with patch.dict(p.os.environ, GITHUB_EVENT_PATH="event.json", GITHUB_SHA=SHA,
                        GITHUB_REF=event["ref"], GITHUB_EVENT_NAME="push", GITHUB_REPOSITORY=p.REPO), \
                patch.object(p.Path, "read_bytes", return_value=json.dumps(event).encode()), \
                patch.object(p, "command", side_effect=[SHA.encode(), b"", catalog(V), catalog(V)]) as cmd, \
                patch.object(p, "GitHub") as api:
            p.main("admit")
            cmd.assert_any_call("git", "merge-base", "--is-ancestor", OLD, SHA)
            api.assert_not_called()
