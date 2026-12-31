"""Read local Git objects. Never check out files or follow a moving ref twice."""
import argparse
from collections import deque
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from zoneinfo import ZoneInfo


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError


def instant(value):
    if value is None:
        return None
    if len(value) < 16 or value[10] not in "T ":
        raise ValueError
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError
    return stamp.astimezone(timezone.utc)


def options():
    p = Parser(allow_abbrev=False)
    p.add_argument("--repo", required=True, type=Path)
    group = p.add_mutually_exclusive_group(required=True)
    for name in ("sha", "day", "start"):
        group.add_argument("--" + name)
    for name in ("end", "zone", "as-of", "ref"):
        p.add_argument("--" + name)
    p.add_argument("--max-commits", type=int, default=250)
    a = p.parse_args()
    if (not 1 <= a.max_commits <= 5000 or "" in vars(a).values()
            or bool(a.day) != bool(a.zone) or bool(a.start) != bool(a.end)):
        raise ValueError
    if a.day:
        zone = ZoneInfo(a.zone)
        day = date.fromisoformat(a.day)
        a.start, a.end = [datetime.combine(day + timedelta(days=i), datetime.min.time(),
                                          zone).isoformat() for i in (0, 1)]
    a.start, a.end, a.as_of = map(instant, (a.start, a.end, a.as_of))
    if a.start and a.start >= a.end:
        raise ValueError
    return a


def reader(repo):
    repo = repo.resolve(strict=True)
    env = {k: os.environ[k] for k in ("PATH", "SystemRoot", "WINDIR") if k in os.environ}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
               GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1",
               GIT_ALLOW_PROTOCOL="", GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0")

    def git(*args):
        return subprocess.check_output(
            ["git", "--no-pager", "-c", "core.fsmonitor=false", "-c", "log.showSignature=false",
             *args], cwd=repo, env=env, timeout=30,
            stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    # Prevent implicit discovery of a containing repository.
    if git("rev-parse", "--show-prefix").strip(b"\n"):
        raise ValueError
    return git


def token(value):
    return sha256(value).hexdigest()


def delta(git, sha, parents):
    # Raw modes and object IDs avoid textconv, filters and working tree contents.
    try:
        base = parents[:1] or ["--root"]
        raw = git("diff-tree", "--no-ext-diff", "--no-textconv", "--no-renames",
                  "--ignore-submodules=none", "--no-commit-id", "-r", "--raw", "--no-abbrev", "-z", *base, sha)
        if not raw:
            return "empty", []
        parts = raw[:-1].split(b"\0")
        files = []
        whitespace = True
        for meta, path in zip(parts[::2], parts[1::2]):
            old, new, before, after, status = meta[1:].decode().split()
            files.append({"path_id": token(path), "status": status})
            if not whitespace:
                continue
            if old != new or not old.startswith("100") or status != "M":
                whitespace = False
                continue
            blobs = []
            for oid in (before, after):
                if int(git("cat-file", "-s", oid)) > 1048576:
                    break
                blob = git("cat-file", "blob", oid)
                if b"\0" in blob:
                    break
                blobs.append(b"".join(blob.split()))
            whitespace = len(blobs) == 2 and blobs[0] == blobs[1]
        return ("whitespace-candidate" if whitespace else "changed"), files
    except subprocess.CalledProcessError:
        return "unknown", []


def metadata(git, sha):
    header = git("cat-file", "commit", sha).split(b"\n\n", 1)[0]
    parents = [line[7:].decode() for line in header.splitlines() if line.startswith(b"parent ")]
    if any(len(x) != len(sha) or not re.fullmatch("[0-9a-f]+", x) for x in parents):
        raise ValueError
    tree = header.splitlines()[0].removeprefix(b"tree ").decode()
    if len(tree) != len(sha) or not re.fullmatch("[0-9a-f]+", tree):
        raise ValueError
    row = {"sha": sha, "tree": tree, "parents": parents}
    for role in ("author", "committer"):
        line = next(x for x in header.splitlines() if x.startswith(role.encode() + b" "))
        _, seconds, offset = line.rsplit(b" ", 2)
        tz = datetime.strptime(offset.decode(), "%z").tzinfo
        row[role + "_date"] = datetime.fromtimestamp(int(seconds), tz).isoformat()
    return row


def collect(a):
    git = reader(a.repo)
    size = {"sha1": 40, "sha256": 64}[git("rev-parse", "--show-object-format").decode().strip()]
    if a.sha and (not re.fullmatch("[0-9a-fA-F]{%d}" % size, a.sha)
                  or git("cat-file", "-t", a.sha) != b"commit\n"):
        raise ValueError
    sha = a.sha.lower() if a.sha else None
    refs = {}
    for line in git("for-each-ref", "--sort=refname", "--format=%(objectname) %(refname)",
                    "refs/heads", "refs/remotes", "refs/tags").splitlines():
        oid, name = line.split(b" ", 1)
        refs[name] = oid.decode()
    if a.ref:
        tip = git("rev-parse", "--verify", refs[os.fsencode(a.ref)] + "^{commit}").decode().strip()
    elif sha:
        tip = sha
    else:
        tip = git("rev-parse", "--verify", "HEAD^{commit}").decode().strip()

    queue = deque([tip])
    child = {tip: None}
    visited = {}
    rows = []
    excluded = False
    scanned = 0
    missing = False
    while queue and scanned < a.max_commits:
        oid = queue.popleft()
        scanned += 1
        try:
            row = metadata(git, oid)
        except subprocess.CalledProcessError:
            missing = True
            continue
        visited[oid] = row["parents"]
        stamp = instant(row["committer_date"])
        if sha == oid or (not sha and a.start <= stamp < a.end):
            if not a.as_of or stamp <= a.as_of:
                row["delta"], row["files"] = delta(git, oid, row["parents"])
                rows.append(row)
            elif sha:
                excluded = True
                break
            if sha:
                path = []
                while oid:
                    path.append(oid)
                    oid = child[oid]
                row["path"] = path
                row["hops"] = [{"sha": x, "parents": visited[x]} for x in path[1:]]
                break
        for parent in row["parents"]:
            if parent not in child:
                child[parent] = oid
                queue.append(parent)

    shallow = git("rev-parse", "--is-shallow-repository").strip() == b"true"
    found = bool(sha and rows)
    truncated = bool(queue and not found and not excluded)
    ancestry = None
    if sha:
        ancestry = "yes" if found else "unknown" if truncated or missing or shallow or sha in child else "no"
    return {"schema": "contribution-audit/v1", "tip": tip, "sha": sha,
            "scope": token(os.fsencode(a.ref)) if a.ref else ("self" if sha else "HEAD"),
            "refs": {token(k): v for k, v in refs.items()},
            "start": a.start, "end": a.end, "as_of": a.as_of,
            "max_commits": a.max_commits, "scanned": scanned, "truncated": truncated,
            "excluded_by_cutoff": excluded, "missing": missing, "shallow": shallow, "ancestry": ancestry,
            "commits": sorted(rows, key=lambda r: (instant(r["committer_date"]), r["sha"]))}


if __name__ == "__main__":
    try:
        print(json.dumps(collect(options()), sort_keys=True, default=str))
    except (ValueError, KeyError, OSError, OverflowError, StopIteration, subprocess.SubprocessError):
        print('{"error":"invalid input or unavailable local evidence","status":"unknown"}')
        sys.exit(2)
