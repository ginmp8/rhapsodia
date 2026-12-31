#!/usr/bin/env python3
"""Isolated, source-bound Codex-native metadata projection for Rhapsodia 0.20.1.

This is the HOST-SPECIFIC Codex projection path for issue #78.  It accepts only
the exact 86 released ``agents/openai.yaml`` files supplied for the audit (by
SHA-256), never modifies canonical files, and writes projected bytes to stdout.

Codex-native policy:
- exact ``CHAT`` policy.products scalar -> ``CHATGPT`` (quote style and indent kept)
- exact unsupported ``api`` policy.products item omitted (canonical source retains
  API intent; no replacement product is invented)
- no scope is added and ``allow_implicit_invocation`` is never changed
- every other byte, including line endings, indentation and trailing-newline
  state, is preserved

The existing pinned Deep Research projection path is intentionally not replaced;
its exact source/projected pair is included here with the same projection.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import sys
from collections.abc import Sequence
from pathlib import Path


SCHEMA_VERSION = "rhapsodia.codex-skill-metadata-projection.v1"
SUPPORTED_HOST = "codex"
MAX_INPUT_BYTES = 64 * 1024
MAX_CATALOG_FILE_BYTES = 2 * 1024 * 1024
# SHA256 over sorted relative skills paths + NUL + each binary SHA256.
CATALOG_SOURCE_SHA256 = "a8df06f974c1eeb72d0fea930f1bea422b9b03965b15fb93b953266d7f5dde23"

MANIFEST_SHA256 = "c9417066f76c4769b3457a86fa15ea83fe9c50df4e520f4b53bba20e50502820"
MANIFEST_PATH = Path(__file__).with_name("codex_metadata_manifest.json")


class ProjectionError(Exception):
    """Raised when input, arguments, host, skill or pinned hash is rejected."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _load_inventory() -> tuple[tuple[str, str, str, str], ...]:
    try:
        data = MANIFEST_PATH.read_bytes()
        if _sha256(data) != MANIFEST_SHA256:
            raise ProjectionError
        manifest = json.loads(data)
        if (manifest.get("schema") != SCHEMA_VERSION or manifest.get("issue") != "rhapsodia#78"
                or manifest.get("host") != SUPPORTED_HOST or manifest.get("package") != "rhapsodia-0.20.1"):
            raise ProjectionError
        raw = manifest["inventory"]
        if not isinstance(raw, list) or len(raw) != 86:
            raise ProjectionError
        return tuple((item["skill"], item["source_sha256"], item["projected_sha256"], item["transform"])
                     for item in raw)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise ProjectionError from None


INVENTORY = _load_inventory()


def _split_eol(line: bytes) -> tuple[bytes, bytes]:
    if line.endswith(b"\r\n"):
        return line[:-2], b"\r\n"
    if line.endswith(b"\n"):
        return line[:-1], b"\n"
    if line.endswith(b"\r"):
        return line[:-1], b"\r"
    return line, b""


def _parse_products(data: bytes):
    """Return (lines, items or None); items carry exact line format metadata."""
    lines = data.splitlines(keepends=True)
    policy_indexes = []
    for index, line in enumerate(lines):
        content, _ = _split_eol(line)
        if content == b"policy:":
            policy_indexes.append(index)
    if len(policy_indexes) > 1:
        raise ProjectionError
    if not policy_indexes:
        return lines, None

    start = policy_indexes[0] + 1
    block_end = len(lines)
    for index in range(start, len(lines)):
        content, _ = _split_eol(lines[index])
        if content and not content.startswith((b" ", b"\t")):
            block_end = index
            break

    products_index = None
    for index in range(start, block_end):
        content, _ = _split_eol(lines[index])
        if content == b"  products:":
            if products_index is not None:
                raise ProjectionError
            products_index = index
    if products_index is None:
        return lines, None

    items = []
    index = products_index + 1
    while index < block_end:
        content, eol = _split_eol(lines[index])
        match = re.match(rb"^( +)- (.+)$", content)
        if not match:
            break
        indent, raw = match.group(1), match.group(2)
        if len(raw) >= 2 and raw.startswith(b'"') and raw.endswith(b'"'):
            quote, value = b'"', raw[1:-1]
        elif len(raw) >= 2 and raw.startswith(b"'") and raw.endswith(b"'"):
            quote, value = b"'", raw[1:-1]
        else:
            quote, value = b"", raw.strip()
        items.append((index, indent, quote, value, eol))
        index += 1
    return lines, items


def _transform_source_bytes(data: bytes, transform: str) -> bytes:
    """Apply one exact format-aware transform to pinned source bytes."""
    if transform == "identity":
        return data
    if transform not in ("chat_to_chatgpt", "omit_api"):
        raise ProjectionError

    lines, items = _parse_products(data)
    if items is None:
        raise ProjectionError

    if transform == "chat_to_chatgpt":
        targets = [item for item in items if item[3] == b"CHAT"]
        if len(targets) != 1:
            raise ProjectionError
        index, indent, quote, _value, eol = targets[0]
        updated = list(lines)
        updated[index] = indent + b"- " + quote + b"CHATGPT" + quote + eol
        return b"".join(updated)

    targets = [item for item in items if item[3] == b"api"]
    if len(targets) != 1 or len(items) <= 1:
        # An API-only policy must not become an unrestricted empty product list.
        raise ProjectionError
    updated = list(lines)
    del updated[targets[0][0]]
    return b"".join(updated)


def _build_index(entries=INVENTORY):
    by_skill = {}
    by_digest = {}
    skill_pattern = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    hash_pattern = re.compile(r"^[0-9a-f]{64}$")

    for entry in entries:
        if not isinstance(entry, tuple) or len(entry) != 4:
            raise ProjectionError
        skill, source_sha, projected_sha, transform = entry
        if not isinstance(skill, str) or not skill_pattern.fullmatch(skill):
            raise ProjectionError
        if not isinstance(source_sha, str) or not hash_pattern.fullmatch(source_sha):
            raise ProjectionError
        if not isinstance(projected_sha, str) or not hash_pattern.fullmatch(projected_sha):
            raise ProjectionError
        if transform not in ("chat_to_chatgpt", "omit_api", "identity"):
            raise ProjectionError
        if transform == "identity" and source_sha != projected_sha:
            raise ProjectionError
        if transform != "identity" and source_sha == projected_sha:
            raise ProjectionError
        if skill in by_skill:
            raise ProjectionError

        if source_sha == projected_sha:
            digest_roles = ((source_sha, "identity"),)
        else:
            digest_roles = ((source_sha, "source"), (projected_sha, "projected"))
        for digest, role in digest_roles:
            existing = by_digest.get(digest)
            if existing is not None:
                raise ProjectionError
            by_digest[digest] = (entry, role)
        by_skill[skill] = entry

    if not by_skill:
        raise ProjectionError
    return by_skill, by_digest


_BY_SKILL, _BY_DIGEST = _build_index()


def _validate_host(host: str) -> None:
    if not isinstance(host, str) or host != SUPPORTED_HOST:
        raise ProjectionError


def _validate_skill_argument(skill: str | None) -> None:
    if skill is None:
        return
    if not isinstance(skill, str) or skill not in _BY_SKILL:
        raise ProjectionError


def project_bytes(
    data: bytes,
    *,
    host: str = SUPPORTED_HOST,
    skill: str | None = None,
) -> bytes:
    """Return exact pinned Codex projection, or exact projected input unchanged."""
    _validate_host(host)
    _validate_skill_argument(skill)
    if not isinstance(data, bytes) or len(data) > MAX_INPUT_BYTES:
        raise ProjectionError

    digest = _sha256(data)
    match = _BY_DIGEST.get(digest)
    if match is None:
        raise ProjectionError
    entry, role = match
    entry_skill, _source_sha, projected_sha, transform = entry

    if skill is not None and skill != entry_skill:
        raise ProjectionError

    if role in ("identity", "projected"):
        return data
    if role != "source":
        raise ProjectionError

    projected = _transform_source_bytes(data, transform)
    if _sha256(projected) != projected_sha:
        raise ProjectionError
    return projected


def _validate_path_text(path: str) -> None:
    if not isinstance(path, str) or not path or "\x00" in path:
        raise ProjectionError
    for separator in ("/", "\\"):
        if ".." in path.split(separator):
            raise ProjectionError


def read_input_file(path: str) -> bytes:
    """Read a bounded regular file without following a symlink or traversal."""
    _validate_path_text(path)
    no_follow = getattr(os, "O_NOFOLLOW", None)
    if no_follow is None:
        raise ProjectionError

    flags = os.O_RDONLY | os.O_NONBLOCK | no_follow
    flags |= getattr(os, "O_CLOEXEC", 0)
    descriptor = -1
    try:
        descriptor = os.open(path, flags)
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_INPUT_BYTES:
            raise ProjectionError

        with os.fdopen(descriptor, "rb", closefd=True) as stream:
            descriptor = -1
            data = stream.read(MAX_INPUT_BYTES + 1)
        if len(data) > MAX_INPUT_BYTES:
            raise ProjectionError
        return data
    except ProjectionError:
        raise
    except (OSError, ValueError, TypeError):
        raise ProjectionError from None
    finally:
        if descriptor >= 0:
            try:
                os.close(descriptor)
            except OSError:
                pass


def _read_catalog_file(path: Path) -> bytes:
    no_follow = getattr(os, "O_NOFOLLOW", None)
    if no_follow is None:
        raise ProjectionError
    descriptor = -1
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NONBLOCK | no_follow | getattr(os, "O_CLOEXEC", 0))
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_CATALOG_FILE_BYTES:
            raise ProjectionError
        with os.fdopen(descriptor, "rb", closefd=True) as stream:
            descriptor = -1
            data = stream.read(MAX_CATALOG_FILE_BYTES + 1)
            if len(data) > MAX_CATALOG_FILE_BYTES:
                raise ProjectionError
            return data
    except (OSError, ValueError, TypeError):
        raise ProjectionError from None
    finally:
        if descriptor >= 0:
            os.close(descriptor)


def _safe_directory(path: Path, *, must_exist: bool) -> Path:
    """Resolve a directory while rejecting symlink components."""
    absolute = Path(os.path.abspath(path))
    parts = [absolute, *absolute.parents]
    for item in reversed(parts):
        try:
            mode = item.lstat().st_mode
        except OSError:
            if must_exist or item != absolute:
                raise ProjectionError from None
            continue
        if stat.S_ISLNK(mode):
            raise ProjectionError
    if must_exist:
        if not absolute.is_dir():
            raise ProjectionError
    elif absolute.exists():
        raise ProjectionError
    return absolute


def materialize_catalog(source_root: str, output_dir: str) -> tuple[int, int]:
    """Copy the fixed 0.20.1 skill catalog into a fresh isolated projection."""
    source = _safe_directory(Path(source_root), must_exist=True)
    target = _safe_directory(Path(output_dir), must_exist=False)
    if source == target or source in target.parents or target in source.parents:
        raise ProjectionError
    skills = source / "skills"
    if skills.is_symlink() or not skills.is_dir():
        raise ProjectionError
    skill_dirs = sorted(path for path in skills.iterdir() if path.is_dir() and not path.is_symlink())
    if len(skill_dirs) != 92:
        raise ProjectionError

    # Validate the complete pinned metadata surface before creating output.
    for skill, source_digest, _projected_digest, _transform in INVENTORY:
        metadata = skills / skill / "agents" / "openai.yaml"
        if metadata.is_symlink() or not metadata.is_file():
            raise ProjectionError
        if _sha256(read_input_file(str(metadata))) != source_digest:
            raise ProjectionError

    files: list[Path] = []
    for directory, child_dirs, names in os.walk(skills, followlinks=False):
        base = Path(directory)
        for name in child_dirs:
            if (base / name).is_symlink():
                raise ProjectionError
        for name in names:
            path = base / name
            if path.is_symlink() or not path.is_file():
                raise ProjectionError
            files.append(path)
    if len(files) != 2844:
        raise ProjectionError
    metadata_files = {
        path.relative_to(skills).as_posix()
        for path in files
        if path.relative_to(skills).parts[-2:] == ("agents", "openai.yaml")
    }
    expected_metadata = {f"{skill}/agents/openai.yaml" for skill, *_ in INVENTORY}
    if len(metadata_files) != 86 or metadata_files != expected_metadata:
        raise ProjectionError

    # The full canonical byte surface, not just metadata, must match the released catalog.
    # Recompute while copying to reject a source change after preflight as well.
    files.sort(key=lambda path: path.relative_to(skills).as_posix())
    def bind(digest, source_file: Path, data: bytes) -> None:
        digest.update(source_file.relative_to(skills).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(hashlib.sha256(data).digest())

    preflight_digest = hashlib.sha256()
    for source_file in files:
        bind(preflight_digest, source_file, _read_catalog_file(source_file))
    if preflight_digest.hexdigest() != CATALOG_SOURCE_SHA256:
        raise ProjectionError

    # Creation is the only write surface; the directory must not already exist.
    try:
        target.mkdir(mode=0o700)
        copied_digest = hashlib.sha256()
        for source_file in files:
            relative = source_file.relative_to(source)
            destination = target / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            data = _read_catalog_file(source_file)
            bind(copied_digest, source_file, data)
            if relative.parts[-2:] == ("agents", "openai.yaml"):
                skill = relative.parts[1]
                data = project_bytes(data, host=SUPPORTED_HOST, skill=skill)
            with destination.open("xb") as stream:
                stream.write(data)
            # Retain owner executability without broadening write/access rights.
            destination.chmod(0o700 if source_file.stat().st_mode & stat.S_IXUSR else 0o600)
        if copied_digest.hexdigest() != CATALOG_SOURCE_SHA256:
            raise ProjectionError
    except (OSError, ValueError, TypeError):
        # Never remove a partial tree: preserve evidence and fail closed.
        raise ProjectionError from None
    return len(skill_dirs), len(files)


def _parse_arguments(arguments: Sequence[str]) -> tuple[str, str, str | None]:
    if not isinstance(arguments, Sequence):
        raise ProjectionError
    materialized = list(arguments)
    recognized = {"--host", "--input", "--skill", "--catalog-root", "--output-dir"}
    values = {}
    index = 0
    while index < len(materialized):
        flag = materialized[index]
        if not isinstance(flag, str) or flag not in recognized:
            raise ProjectionError
        if flag in values or index + 1 >= len(materialized):
            raise ProjectionError
        value = materialized[index + 1]
        if not isinstance(value, str) or not value:
            raise ProjectionError
        values[flag] = value
        index += 2
    if "--catalog-root" in values or "--output-dir" in values:
        if set(values) != {"--catalog-root", "--output-dir"}:
            raise ProjectionError
        return "materialize", values["--catalog-root"], values["--output-dir"]
    if "--host" not in values or "--input" not in values:
        raise ProjectionError
    return values["--host"], values["--input"], values.get("--skill")


def _report_error() -> None:
    sys.stderr.write("projection failed: input or arguments rejected\n")


def main(argv: Sequence[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    try:
        host, path, skill = _parse_arguments(arguments)
        if host == "materialize":
            materialize_catalog(path, skill or "")
            return 0
        _validate_host(host)
        _validate_skill_argument(skill)
        data = read_input_file(path)
        output = project_bytes(data, host=host, skill=skill)
        sys.stdout.buffer.write(output)
        sys.stdout.buffer.flush()
    except (ProjectionError, OSError, ValueError, TypeError):
        _report_error()
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
