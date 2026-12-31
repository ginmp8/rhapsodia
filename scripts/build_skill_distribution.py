#!/usr/bin/env python3
"""Build or verify the shared OpenCode and Hermes release tree offline."""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile

import package_policy
import skill_licenses
from generate_marketplace_manifests import load_catalog

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ("skills", "licenses", "LICENSE", "marketplace/catalog.json")


def encode(value):
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def validate(path):
    for part in path.split("/"):
        if re.fullmatch(r"CON|PRN|AUX|NUL|(?:COM|LPT)[1-9]", part.partition(".")[0].upper()):
            raise ValueError("reserved Windows device name: " + path)
        if not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*", part) or part.endswith("."):
            raise ValueError("unsafe or hidden path: " + path)


def check_links(path):
    for component in (*reversed(path.parents), path):
        if component.is_symlink():
            raise ValueError(f"symbolic link: {component}")


def raise_error(error):
    raise error


def project():
    # Use Git for membership only. Read working bytes through the ZIP policy.
    listing = subprocess.check_output(["git", "ls-files", "-z", "--", *SOURCES], cwd=ROOT)
    tracked = set(listing.decode().split("\0")[:-1])

    def require(path):
        validate(path)
        if path not in tracked:
            raise ValueError("untracked source: " + path)
        check_links(ROOT / path)

    require("marketplace/catalog.json")
    require("LICENSE")
    require("licenses/skill-assets.json")
    check_links(ROOT / "skills")
    registry = json.loads((ROOT / "licenses/skill-assets.json").read_bytes())
    for row in registry["skills"]:
        name = row["name"]
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
            raise ValueError("invalid skill name: " + name)
        require(f"skills/{name}/SKILL.md")
        for notice in row["notices"]:
            require(notice["canonical"])
    registry = skill_licenses.registry(ROOT)
    version = load_catalog()["marketplace"]["version"]
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("invalid release version")

    tree, index, seen = {}, [], {}

    def add(path, data):
        validate(path)
        for parent in reversed(Path(path).parents):
            key = parent.as_posix().lower()
            if seen.setdefault(key, parent.as_posix()) != parent.as_posix():
                raise ValueError("directory collision: " + path)
        if path.lower() in seen:
            raise ValueError("file collision: " + path)
        seen[path.lower()] = None
        tree[path] = data

    pending = {p for p in tracked if p.startswith("skills/") and
               not any(map(package_policy.excluded_name, p.split("/")[2:]))}
    for row in registry["skills"]:
        name = row["name"]
        prefix = f"skills/{name}/"
        package = ROOT / prefix
        # Policy.files silently skips links and unreadable directories.
        for directory, dirs, files in os.walk(package, onerror=raise_error):
            skipped = package_policy.copy_ignore(directory, dirs + files)
            dirs[:] = [d for d in dirs if d not in skipped]
            for entry in dirs + files:
                if entry not in skipped:
                    validate(entry)

        hashes = {}
        for file in package_policy.files(package):
            path = file.relative_to(ROOT).as_posix()
            if path in pending:
                pending.remove(path)
                data = file.read_bytes()
                add(path, data)
                hashes[path[len(prefix):]] = digest(data)
        for relative, data in skill_licenses.restore(name, ROOT, registry).items():
            validate(relative)
            if (package / relative).exists():
                raise ValueError("legal asset collides with skill source: " + relative)
            add(prefix + relative, data)
            hashes[relative] = digest(data)
        index.append(dict(name=name, version=version + "-" + digest(encode(hashes)),
                          files=sorted(hashes)))
    if pending:
        raise ValueError("missing package source: " + min(pending))
    add("skills/index.json", encode({"skills": index}))
    add("manifest.json", encode({"version": version, "sha256": {
        path: digest(data) for path, data in tree.items()}}))
    return tree


def verify(output, tree):
    expected = set(tree)
    for path in tree:
        expected.update(p.as_posix() for p in Path(path).parents if p != Path("."))
    for directory, dirs, files in os.walk(output, onerror=raise_error):
        for name in dirs + files:
            file = Path(directory) / name
            path = file.relative_to(output).as_posix()
            if file.is_symlink() or path not in expected:
                raise ValueError("unexpected entry: " + path)
            expected.remove(path)
            if path in tree:
                if not file.is_file() or file.read_bytes() != tree[path]:
                    raise ValueError("changed file: " + path)
            elif not file.is_dir():
                raise ValueError("expected directory: " + path)
    if expected:
        raise ValueError("missing entry: " + min(expected))


def publish(stage, output):
    # Ordinary POSIX rename can silently replace an empty destination directory.
    rename = getattr(ctypes.CDLL(None, use_errno=True), "renameat2", None)
    if rename is None:
        raise OSError("atomic publication requires Linux renameat2")
    if rename(-100, os.fsencode(stage), -100, os.fsencode(output), 1):  # RENAME_NOREPLACE
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), output)


def run(command, output):
    if ".." in output.parts:
        raise ValueError("parent traversal in destination")
    output = output.absolute()
    check_links(output)
    if output.is_relative_to(ROOT) or not output.parent.is_dir():
        raise ValueError("use an existing parent outside the repository")
    for parent in output.parents:
        mode = parent.stat().st_mode
        if mode & stat.S_IWOTH and not mode & stat.S_ISVTX:
            raise ValueError("unsafe writable parent")
    if command == "build" and output.exists():
        raise FileExistsError(output)
    if subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no",
                                "--", *SOURCES], cwd=ROOT):
        raise ValueError("tracked distribution sources must be clean")
    tree = project()
    if command == "verify":
        verify(output, tree)
    elif command == "build":
        with tempfile.TemporaryDirectory(dir=output.parent, prefix=".distribution-") as tmp:
            stage = Path(tmp)
            for path, data in tree.items():
                file = stage / path
                file.parent.mkdir(parents=True, exist_ok=True)
                with file.open("xb") as stream:
                    stream.write(data)
            verify(stage, tree)
            publish(stage, output)
    else:
        raise ValueError("unknown command")
    return digest(tree["manifest.json"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["build", "verify"])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        print("manifest.json SHA256", run(args.command, args.output))
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
