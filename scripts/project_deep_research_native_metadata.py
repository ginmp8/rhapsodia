#!/usr/bin/env python3
"""Project one pinned Deep Research manifest for the native Codex CLI."""

from __future__ import annotations

import hashlib
import os
import stat
import sys
from collections.abc import Sequence


SOURCE_SHA256 = "f30252b5add48073dc259e41edbb68a926eec54b2ed7e611b267a1c81f1791cf"
PROJECTED_SHA256 = "ebec61ea1da01a342d1de7f383b4cda91b0043df7226d18d066e4427f08de800"
MAX_INPUT_BYTES = 64 * 1024

SOURCE_CHAT_LINE = b"  - CHAT\n"
PROJECTED_CHAT_LINE = b"  - CHATGPT\n"


class ProjectionError(Exception):
    """Raised when input is not one of the two pinned byte sequences."""


def project_bytes(data: bytes) -> bytes:
    """Return the pinned native projection, or an exact projected input."""
    if not isinstance(data, bytes) or len(data) > MAX_INPUT_BYTES:
        raise ProjectionError

    digest = hashlib.sha256(data).hexdigest()
    if digest == PROJECTED_SHA256:
        return data
    if digest != SOURCE_SHA256:
        raise ProjectionError

    if data.count(SOURCE_CHAT_LINE) != 1:
        raise ProjectionError

    projected = data.replace(SOURCE_CHAT_LINE, PROJECTED_CHAT_LINE, 1)
    if hashlib.sha256(projected).hexdigest() != PROJECTED_SHA256:
        raise ProjectionError
    return projected


def read_input_file(path: str) -> bytes:
    """Read a bounded regular file without following a symlink."""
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


def _report_error() -> None:
    sys.stderr.write("projection failed: input or arguments rejected\n")


def main(argv: Sequence[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if len(arguments) != 2 or arguments[0] != "--input" or not arguments[1]:
        _report_error()
        return 2

    try:
        output = project_bytes(read_input_file(arguments[1]))
        sys.stdout.buffer.write(output)
        sys.stdout.buffer.flush()
    except (ProjectionError, OSError, ValueError, TypeError):
        _report_error()
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
