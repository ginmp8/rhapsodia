"""Trusted main only. A missing or ambiguous observation stops publication."""
import base64
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit
import zipfile

REPO = "ginmp8/rhapsodia"
GATES = ("helix-release.yml", "runtime-portability.yml")
LIMIT = 128 << 20


class Hold(Exception):
    pass


def require(ok):
    if not ok:
        raise Hold()


def positive(value):
    require(type(value) is int and value > 0)
    return value


def digest(data):
    return hashlib.sha256(data).hexdigest()


def push(event, kind, repo, sha):
    require(kind == "push" and repo == event["repository"]["full_name"] == REPO)
    require(event["repository"]["fork"] is False and event["ref"] == "refs/heads/main")
    require(all(event[k] is False for k in ("created", "forced", "deleted")))
    for value in (event["before"], event["after"]):
        require(re.fullmatch("[0-9a-f]{40}", value) and value != "0"*40)
    require(event["before"] != sha == event["after"])
    return event["before"]


def version(v):
    require(isinstance(v, str) and len(v) <= 100 and
            re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", v))
    return tuple(map(int, v.split(".")))


def change(before, after):
    def read(raw):
        doc = json.loads(raw)
        v = doc["plugin"]["version"]
        require(v == doc["marketplace"]["version"])
        return v
    old, new = read(before), read(after)
    require(version(old) <= version(new))
    return new if old != new else None


def notes_text(data):
    require(isinstance(data, bytes) and 0 < len(data) <= 65536 and b"\0" not in data)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise Hold() from None
    require(text.strip())
    return text


def gate(run, file, sha):
    require(run["path"] == ".github/workflows/" + file and run["head_sha"] == sha
            and run["head_branch"] == "main" and run["event"] == "push"
            and run["head_repository"]["full_name"] == REPO
            and run["status"] == "completed" and run["conclusion"] == "success")
    return dict(path=run["path"], run=positive(run["id"]), attempt=positive(run["run_attempt"]),
                sha=sha, event="push", branch="main", status="completed", conclusion="success")


def unpack(raw, name):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(z.namelist() == [name] and 0 < z.getinfo(name).file_size <= LIMIT)
        return z.read(name)


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def verify(actual, expected):
    require(canonical(actual) == canonical(expected))


def check_asset(asset, v, data):
    require(asset["name"] == f"rhapsodia-{v}.zip" and asset["state"] == "uploaded"
            and asset["size"] == len(data) and asset["digest"] == "sha256:"+digest(data))


def classify(tag, release, sha, v, notes, data):
    require(tag in (None, sha))
    if release is None:
        return ("new" if tag is None else "tag"), None
    require(tag == sha and release["tag_name"] == "v"+v and release["name"] == v
            and release["body"] == notes_text(notes) and release["prerelease"] is False
            and type(release["draft"]) is bool)
    rid = positive(release["id"])
    if release["draft"]:
        require(release.get("target_commitish") == sha)
    assets = release["assets"]
    if assets == [] and release["draft"]:
        return "empty", rid
    require(len(assets) == 1)
    check_asset(assets[0], v, data)
    return ("draft" if release["draft"] else "done"), rid


def publish(api, guard, sha, v, notes, data):
    # Every transition, including an ambiguous response, requires fresh readback.
    def observe():
        guard()
        return api.state(sha, v, notes, data)

    def advance(method, path, body, expected):
        response = None
        try:
            response = api.write(method, path, body)
        except (OSError, http.client.HTTPException):
            pass
        state, identity = observe()
        require(state == expected)
        if response is not None:
            require(isinstance(response, dict))
            if expected == "tag":
                require(response["ref"] == body["ref"] and response["object"]["type"] == "commit"
                        and response["object"]["sha"] == sha)
            elif expected == "draft":
                positive(response["id"])
                check_asset(response, v, data)
            else:
                require(classify(sha, response, sha, v, notes, data) == (state, identity))
        return identity

    state, rid = observe()
    if state == "done":
        return
    if state == "new":
        advance("POST", "/git/refs", dict(ref="refs/tags/v"+v, sha=sha), "tag")
        state = "tag"
    if state == "tag":
        rid = advance("POST", "/releases", dict(tag_name="v"+v, target_commitish=sha,
                      name=v, body=notes_text(notes), draft=True, prerelease=False), "empty")
        state = "empty"
    if state == "empty":
        require(advance("POST", f"/releases/{rid}/assets?name=rhapsodia-{v}.zip",
                        data, "draft") == rid)
    else:
        require(state == "draft")
    require(advance("PATCH", f"/releases/{rid}",
                    dict(tag_name="v"+v, target_commitish=sha, draft=False), "done") == rid)


class GitHub:
    def request(self, path, method="GET", body=None, archive=False):
        upload = isinstance(body, bytes)
        host = "uploads.github.com" if upload else "api.github.com"
        headers = {"Authorization": "Bearer " + os.environ["GH_TOKEN"],
                   "User-Agent": "rhapsodia-stable",
                   "Content-Type": "application/zip" if upload else "application/json"}
        payload = body if upload or body is None else canonical(body)
        conn = http.client.HTTPSConnection(host, timeout=30)
        try:
            conn.request(method, "/repos/"+REPO+path, payload, headers)
            response = conn.getresponse()
            if archive:
                require(response.status == 302)
                target = urlsplit(response.getheader("Location"))
                require(target.scheme == "https" and target.hostname.endswith(
                    (".blob.core.windows.net", ".actions.githubusercontent.com")))
                # Never forward authorization to signed storage URLs.
                conn.close()
                conn = http.client.HTTPSConnection(target.hostname, timeout=30)
                conn.request("GET", target.path+"?"+target.query)
                response = conn.getresponse()
            if method != "GET":
                if response.status >= 500:
                    raise OSError("uncertain write")
                if response.status != (201 if method == "POST" else 200):
                    return False
                try:
                    result = json.loads(response.read(2 << 20))
                    return result if isinstance(result, dict) else False
                except ValueError:
                    return False
            require(response.status == 200)
            raw = response.read(LIMIT+1)
            require(len(raw) <= LIMIT)
            return raw if archive else json.loads(raw)
        finally:
            conn.close()

    def write(self, method, path, body):
        return self.request(path, method, body)

    def gates(self, sha, tries=1):
        for attempt in range(tries):
            found = []
            for file in GATES:
                result = self.request(f"/actions/workflows/{file}/runs?event=push&branch=main&head_sha={sha}")
                runs = result["workflow_runs"]
                require(result["total_count"] == len(runs) <= 1)
                if not runs or runs[0]["status"] in ("queued", "in_progress", "waiting", "pending"):
                    continue
                found.append(gate(runs[0], file, sha))
            if len(found) == len(GATES):
                return found
            if attempt+1 < tries:
                time.sleep(30)
        raise Hold()

    def artifact(self, build, name):
        run = build["run"]
        listing = self.request(f"/actions/runs/{run}/artifacts")
        require(listing["total_count"] == len(listing["artifacts"]) == 1)
        item = listing["artifacts"][0]
        require(item["expired"] is False and item["name"] == name
                and item["workflow_run"]["id"] == run
                and item["workflow_run"]["head_sha"] == build["sha"])
        # Run-level artifacts lack an attempt ID. Never inherit an earlier upload.
        if build["attempt"] > 1:
            latest = self.request(f"/actions/runs/{run}/attempts/{build['attempt']}")
            verify(gate(latest, GATES[0], build["sha"]), build)
            times = latest["run_started_at"], item["created_at"], latest["updated_at"]
            require(all(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", t)
                        for t in times))
            require(times[0] < times[1] <= times[2])
        return positive(item["id"])

    def state(self, sha, v, notes, data):
        refs = self.request("/git/matching-refs/tags/v"+v)
        require(isinstance(refs, list) and len(refs) < 100)
        exact = [r["object"] for r in refs if r["ref"] == "refs/tags/v"+v]
        tag = None
        if exact:
            require(len(exact) == 1 and exact[0]["type"] == "commit")
            tag = exact[0]["sha"]
            require(tag == sha)
        releases = self.request("/releases?per_page=100")
        require(isinstance(releases, list) and len(releases) < 100)
        match = []
        for release in releases:
            name = release["tag_name"]
            require(type(release["prerelease"]) is bool)
            if name == "v"+v:
                match.append(release)
            elif release["prerelease"] is False:
                require(name.startswith("v") and version(name[1:]) < version(v))
        require(len(match) <= 1)
        return classify(tag, match[0] if match else None, sha, v, notes, data)


def command(*args):
    env = os.environ.copy()
    env.pop("GH_TOKEN", None)
    return subprocess.check_output(args, env=env, timeout=180, stderr=subprocess.PIPE)


def rebuild(v):
    def run(script, *args):
        command(sys.executable, "-B", "scripts/"+script+".py", "--version", v, *args)
    run("validate_release_source_manifest", "--check")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/"build.zip"
        run("build_release_archive", "--output", str(path))
        return path.read_bytes()


def check_main(api, sha, v):
    """Allow ordinary merges only with a complete pinned comparison and unchanged version.

    Never substitute the descendant for the tested release target. Reject truncated
    comparisons, rewritten ancestry and tip movement during the catalog read.
    """
    def main_tip():
        ref = api.request("/git/ref/heads/main")
        tip = ref["object"]["sha"]
        require(ref["ref"] == "refs/heads/main" and ref["object"]["type"] == "commit"
                and re.fullmatch("[0-9a-f]{40}", tip) and tip != "0"*40)
        return tip

    tip = main_tip()
    if tip == sha:
        return
    diff = api.request(f"/compare/{sha}...{tip}")
    commits = diff["commits"]
    require(diff["status"] == "ahead" and type(diff["behind_by"]) is int and diff["behind_by"] == 0
            and diff["base_commit"]["sha"] == diff["merge_base_commit"]["sha"] == sha
            and positive(diff["ahead_by"]) == positive(diff["total_commits"]) == len(commits)
            and commits[-1]["sha"] == tip)
    path = "marketplace/catalog.json"
    file = api.request(f"/contents/{path}?ref={tip}")
    require(file["type"] == "file" and file["path"] == path and file["encoding"] == "base64")
    raw = base64.b64decode(file["content"].replace("\n", ""), validate=True)
    require(hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest() == file["sha"])
    catalog = json.loads(raw)
    require(catalog["plugin"]["version"] == catalog["marketplace"]["version"] == v)
    require(main_tip() == tip)


def transfer(api, mode, folder, before, sha, v, notes, manifest, run, attempt):
    title = "rhapsodia-"+v
    name = title+".zip"
    gates = api.gates(sha, 70 if mode == "admit" else 1)
    artifact = api.artifact(gates[0], title)
    local = rebuild(v)
    receipt = dict(schema="rhapsodia-stable/v1", repository=REPO, before=before, sha=sha,
                   version=v, run=positive(run), attempt=positive(attempt), gates=gates,
                   artifact_id=artifact, asset=name, size=len(local), sha256=digest(local),
                   notes_sha256=digest(notes), source_manifest_sha256=digest(manifest))

    def guard():
        verify(api.gates(sha), gates)
        require(api.artifact(gates[0], title) == artifact)
        check_main(api, sha, v)

    path = folder/"receipt.json"
    if mode == "admit":
        raw = api.request(f"/actions/artifacts/{artifact}/zip", archive=True)
        data = unpack(raw, name)
        require(data == local)
        guard()
        folder.mkdir()
        (folder/name).write_bytes(data)
        path.write_bytes(canonical(receipt))
        return digest(path.read_bytes())
    require(mode == "publish" and digest(path.read_bytes()) == os.environ["RECEIPT"])
    require(path.read_bytes() == canonical(receipt))
    data = (folder/name).read_bytes()
    require(data == local)
    publish(api, guard, sha, v, notes, data)


def main(mode):
    env = os.environ
    event = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_bytes())
    sha = env["GITHUB_SHA"]
    before = push(event, env["GITHUB_EVENT_NAME"], env["GITHUB_REPOSITORY"], sha)
    require(env["GITHUB_REF"] == event["ref"] and command("git", "rev-parse", "HEAD").decode().strip() == sha)
    command("git", "merge-base", "--is-ancestor", before, sha)
    catalog = "marketplace/catalog.json"
    v = change(command("git", "show", before+":"+catalog), command("git", "show", sha+":"+catalog))
    if v is None:
        require(mode == "admit")
        print("Unchanged version")
        return
    require(not command("git", "status", "--porcelain", "--ignored"))
    notes = command("git", "show", f"{sha}:docs/releases/{v}.md")
    notes_text(notes)
    manifest = command("git", "show", f"{sha}:docs/releases/source-manifest-{v}.json")
    value = transfer(GitHub(), mode, Path(env["RUNNER_TEMP"])/"stable", before, sha, v,
                     notes, manifest, int(env["GITHUB_RUN_ID"]), int(env["GITHUB_RUN_ATTEMPT"]))
    if mode == "admit":
        with open(env["GITHUB_OUTPUT"], "a") as output:
            print("receipt="+value, file=output)


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except Exception:
        sys.exit("HOLD: stable publication could not be verified")
