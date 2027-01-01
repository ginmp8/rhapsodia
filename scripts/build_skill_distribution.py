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
from project_opencode_policy import project_skill_bytes, read_implicit_policy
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


def project(*, opencode=False):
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
        policy_path = prefix + "agents/openai.yaml"
        policy = None
        if opencode and policy_path in tracked:
            require(policy_path)
            policy = read_implicit_policy((ROOT / policy_path).read_bytes())
        for file in package_policy.files(package):
            path = file.relative_to(ROOT).as_posix()
            if path in pending:
                pending.remove(path)
                data = file.read_bytes()
                if opencode and path == prefix + "SKILL.md":
                    data = project_skill_bytes(data, policy, digest(data))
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


def _exchange_directories(active, staged):
    import ctypes
    import errno
    import os

    libc = ctypes.CDLL(None, use_errno=True)
    try:
        renameat2 = libc.renameat2
    except AttributeError:
        raise OSError(errno.ENOSYS, os.strerror(errno.ENOSYS))
    renameat2.argtypes = [
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_uint,
    ]
    renameat2.restype = ctypes.c_int
    result = renameat2(
        -100,
        os.fsencode(active),
        -100,
        os.fsencode(staged),
        2,
    )
    if result != 0:
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err))


def _verify_manifest_tree(root, expected_manifest_sha256):
    if not isinstance(expected_manifest_sha256, str) or re.fullmatch(r"[0-9a-f]{64}", expected_manifest_sha256) is None:
        raise ValueError("invalid trusted manifest digest")

    try:
        root_path = Path(root)
    except TypeError:
        raise ValueError("invalid tree root")

    try:
        root_stat = os.lstat(root_path)
    except OSError:
        raise ValueError("tree root is missing or unreadable")
    if stat.S_ISLNK(root_stat.st_mode) or not stat.S_ISDIR(root_stat.st_mode):
        raise ValueError("tree root must be a real directory")

    def _read_regular_file(path, message):
        try:
            file_stat = os.lstat(path)
        except OSError:
            raise ValueError(message)
        if stat.S_ISLNK(file_stat.st_mode) or not stat.S_ISREG(file_stat.st_mode):
            raise ValueError(message)
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        try:
            fd = os.open(str(path), flags)
        except OSError:
            raise ValueError(message)
        try:
            try:
                opened_stat = os.fstat(fd)
            except OSError:
                raise ValueError(message)
            if not stat.S_ISREG(opened_stat.st_mode):
                raise ValueError(message)
            with os.fdopen(fd, "rb") as handle:
                fd = -1
                try:
                    return handle.read()
                except OSError:
                    raise ValueError(message)
        finally:
            if fd >= 0:
                try:
                    os.close(fd)
                except OSError:
                    pass

    manifest_path = root_path / "manifest.json"
    manifest_bytes = _read_regular_file(manifest_path, "manifest.json is missing or not a regular file")
    if digest(manifest_bytes) != expected_manifest_sha256:
        raise ValueError("manifest.json digest does not match trusted digest")

    def _strict_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result

    def _reject_constant(value):
        raise ValueError("invalid JSON constant")

    try:
        manifest = json.loads(
            manifest_bytes.decode("utf-8"),
            object_pairs_hook=_strict_object,
            parse_constant=_reject_constant,
        )
    except (UnicodeDecodeError, ValueError):
        raise ValueError("manifest.json is not strict JSON")

    if not isinstance(manifest, dict) or set(manifest.keys()) != {"version", "sha256"}:
        raise ValueError("manifest.json must have version and sha256 keys")
    version = manifest["version"]
    if not isinstance(version, str) or re.fullmatch(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)", version) is None:
        raise ValueError("manifest.json has invalid version")
    sha256_map = manifest["sha256"]
    if not isinstance(sha256_map, dict) or not sha256_map:
        raise ValueError("manifest.json sha256 map must be a nonempty object")

    expected_digests = {}
    expected_files = {"manifest.json"}
    for path, expected_hash in sha256_map.items():
        if not isinstance(path, str) or not path or "\x00" in path:
            raise ValueError("manifest.json contains invalid path")
        validated = validate(path)
        if validated is False:
            raise ValueError("manifest.json contains invalid path")
        try:
            relative = Path(path)
        except (TypeError, ValueError):
            raise ValueError("manifest.json contains invalid path")
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("manifest.json contains invalid path")
        normalized = relative.as_posix()
        if path != normalized:
            raise ValueError("manifest.json contains invalid path")
        if normalized in ("", ".") or normalized == "manifest.json":
            raise ValueError("manifest.json contains invalid or self-referential path")
        if normalized in expected_files:
            raise ValueError("manifest.json contains duplicate path")
        if not isinstance(expected_hash, str) or re.fullmatch(r"[0-9a-f]{64}", expected_hash) is None:
            raise ValueError("manifest.json contains invalid payload digest")
        expected_files.add(normalized)
        expected_digests[normalized] = expected_hash

    expected_dirs = set()
    for file_name in expected_files:
        parent = Path(file_name).parent
        while parent != Path("."):
            expected_dirs.add(parent.as_posix())
            parent = parent.parent
    if expected_files & expected_dirs:
        raise ValueError("manifest.json path conflicts with directory")
    folded_paths = set()
    for path in expected_files | expected_dirs:
        folded = path.casefold()
        if folded in folded_paths:
            raise ValueError("manifest.json contains casefold path collision")
        folded_paths.add(folded)

    actual_files = set()
    actual_dirs = set()
    stack = [("", root_path)]
    while stack:
        relative_dir, directory_path = stack.pop()
        try:
            with os.scandir(directory_path) as iterator:
                directory_entries = list(iterator)
        except OSError:
            raise ValueError("tree directory is unreadable")
        for entry in directory_entries:
            relative_name = f"{relative_dir}/{entry.name}" if relative_dir else entry.name
            entry_path = directory_path / entry.name
            try:
                entry_stat = os.lstat(entry_path)
            except OSError:
                raise ValueError("tree entry is unreadable")
            if stat.S_ISLNK(entry_stat.st_mode):
                raise ValueError("tree contains a symbolic link")
            if stat.S_ISDIR(entry_stat.st_mode):
                if relative_name not in expected_dirs:
                    raise ValueError("tree contains an unexpected directory")
                actual_dirs.add(relative_name)
                stack.append((relative_name, entry_path))
            elif stat.S_ISREG(entry_stat.st_mode):
                if relative_name not in expected_files:
                    raise ValueError("tree contains an unexpected file")
                actual_files.add(relative_name)
            else:
                raise ValueError("tree contains a nonregular entry")

    if actual_files != expected_files or actual_dirs != expected_dirs:
        raise ValueError("tree entries do not match manifest.json")

    for relative_name, expected_hash in expected_digests.items():
        payload_path = root_path / Path(relative_name)
        payload = _read_regular_file(payload_path, "manifest payload is missing or not a regular file")
        if digest(payload) != expected_hash:
            raise ValueError("manifest payload digest mismatch")


def _promote_verified_pair(parent, active_name, staged_name, active_digest, staged_digest):
    """Cooperatively exchange verified active/staged trees; reverse names with the same digests to roll back."""
    import errno
    try:
        import fcntl
    except ImportError:
        raise OSError(errno.ENOSYS, os.strerror(errno.ENOSYS))

    try:
        parent_path = Path(parent)
    except (TypeError, ValueError):
        raise ValueError("invalid promotion parent")
    if not parent_path.is_absolute():
        raise ValueError("promotion parent must be absolute")
    for name in (active_name, staged_name):
        if not isinstance(name, str) or not name or name in (".", "..") or Path(name).name != name:
            raise ValueError("invalid sibling name")
        validate(name)
    if active_name.casefold() == staged_name.casefold():
        raise ValueError("sibling names must be distinct")
    check_links(parent_path)
    try:
        parent_stat = os.lstat(parent_path)
    except OSError:
        raise ValueError("promotion parent is missing or unreadable")
    if stat.S_ISLNK(parent_stat.st_mode) or not stat.S_ISDIR(parent_stat.st_mode):
        raise ValueError("promotion parent must be a real directory")
    if os.path.realpath(parent_path) != str(parent_path):
        raise ValueError("promotion parent must be canonical")
    if parent_stat.st_uid != os.geteuid():
        raise ValueError("promotion parent must be owned by current user")
    if parent_stat.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
        raise ValueError("promotion parent must not be group or world writable")

    nofollow = getattr(os, "O_NOFOLLOW", None)
    if nofollow is None or not hasattr(fcntl, "flock"):
        raise OSError(errno.ENOSYS, os.strerror(errno.ENOSYS))
    fd = os.open(parent_path / ".promote.lock", os.O_RDWR | os.O_CREAT | nofollow, 0o600)
    try:
        lock_stat = os.fstat(fd)
        if (not stat.S_ISREG(lock_stat.st_mode) or lock_stat.st_uid != os.geteuid()
                or lock_stat.st_nlink != 1):
            raise ValueError("promotion lock must be singular, owned, and regular")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        active_path = parent_path / active_name
        staged_path = parent_path / staged_name
        check_links(active_path)
        check_links(staged_path)
        _verify_manifest_tree(active_path, active_digest)
        _verify_manifest_tree(staged_path, staged_digest)
        # Cooperative locking only; external directory rename races are outside this model.
        _exchange_directories(active_path, staged_path)
    finally:
        os.close(fd)


def run(command, output, *, opencode=False):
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
    tree = project(opencode=opencode)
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
    parser.add_argument("--opencode", action="store_true", help="project explicit invocation metadata for OpenCode only")
    args = parser.parse_args()
    try:
        print("manifest.json SHA256", run(args.command, args.output, opencode=args.opencode))
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
