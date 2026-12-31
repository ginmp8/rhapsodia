#!/usr/bin/env python3
"""Deterministically scan text-like files for likely credential exposure."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

SCHEMA_VERSION = 1
DEFAULT_MAX_FILE_BYTES = 2 * 1024 * 1024

IGNORE_DIRS = {
    ".git", ".hg", ".svn", ".idea", ".vscode", ".venv", "venv",
    "node_modules", ".pytest_cache", ".mypy_cache", "__pycache__",
}

TEXT_EXTENSIONS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".cs", ".go", ".rb", ".php",
    ".blood", ".rs", ".swift", ".kt", ".kts", ".scala", ".groovy", ".gradle", ".sh", ".bash",
    ".zsh", ".ps1", ".yaml", ".yml", ".json", ".toml", ".ini", ".cfg", ".conf",
    ".config", ".env", ".properties", ".tf", ".tfvars", ".hcl", ".xml", ".html",
    ".md", ".txt", ".sql", ".dockerfile", ".pem", ".key", ".crt", ".cer", ".lock",
    ".props", ".targets", ".csproj", ".fsproj", ".vbproj",
}

SYNTHETIC_PATTERNS = [
    re.compile(r"(?i)your[_ -]?(api[_ -]?key|token|secret|password)"),
    re.compile(r"(?i)(example|sample|dummy|fake|test|synthetic|changeme|replace[_ -]?me)"),
]

# rule, regex, provisional detector severity hint, detector confidence, evidence kind, priority
PATTERNS = [
    ("private_key_block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "critical", "likely", "private-key", 10),
    ("aws_access_key_id", re.compile(r"\b(A3T[A-Z0-9]|AKIA|AGPA|AIDA|AROA|ASIA)[A-Z0-9]{16}\b"), "high", "likely", "provider-token", 20),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b"), "high", "likely", "provider-token", 20),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"), "high", "likely", "provider-token", 20),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z\-_]{20,}\b"), "high", "likely", "provider-token", 20),
    ("stripe_live_key", re.compile(r"\bsk_live_[0-9A-Za-z]{16,}\b"), "critical", "likely", "provider-token", 20),
    ("authorization_header", re.compile(r"(?i)[\'\"]?authorization[\'\"]?\s*[:=]\s*[\'\"]?(bearer\s+[A-Za-z0-9._\-+/=]{8,})"), "high", "likely", "authorization", 30),
    ("database_uri", re.compile(r"\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|mssql|amqp)://[^\s:@/]+:[^\s@/]+@[^\s]+"), "high", "likely", "database-uri", 30),
    ("generic_assignment", re.compile(r"(?i)\b(password|passwd|pwd|secret|api[_-]?key|access[_-]?key|secret[_-]?key|client[_-]?secret|connection[_-]?string|token)\b\s*[:=]\s*[\'\"]?([^\'\"\s]{6,})"), "medium", "possible", "assignment", 80),
]

SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}


@dataclass(frozen=True)
class Finding:
    id: str
    path: str
    line: int
    severity: str
    confidence: str
    rule: str
    evidence: str


@dataclass(frozen=True)
class Skipped:
    path: str
    reason: str


def is_probably_synthetic(value: str) -> bool:
    normalized = value.strip().strip("'\"")
    return any(pattern.search(normalized) for pattern in SYNTHETIC_PATTERNS)


def is_text_file(path: Path) -> bool:
    if path.name in {"Dockerfile", "Containerfile"}:
        return True
    return path.suffix.lower() in TEXT_EXTENSIONS or path.name.startswith(".")


def is_link_or_reparse(path_info: os.stat_result) -> bool:
    reparse_attribute = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    attributes = getattr(path_info, "st_file_attributes", 0)
    return stat.S_ISLNK(path_info.st_mode) or bool(attributes & reparse_attribute)


def relative_walk_error_path(filename: str | bytes | None, root: Path) -> str:
    if filename is None:
        return "."
    try:
        root_path = os.path.abspath(os.fspath(root))
        error_path = os.path.abspath(os.fsdecode(filename))
        relative = os.path.relpath(error_path, root_path)
    except (OSError, ValueError):
        return "."
    if relative in (os.curdir, ""):
        return "."
    if relative == os.pardir or relative.startswith(os.pardir + os.sep) or os.path.isabs(relative):
        return "."
    return Path(relative).as_posix()


def relative_name(path: Path, root: Path, root_is_file: bool) -> str:
    if root_is_file:
        return path.name
    return path.relative_to(root).as_posix()


def finding_id(path: str, line: int, rule: str, occurrence: int = 0) -> str:
    material = f"{path}\n{line}\n{rule}\n{occurrence}".encode("utf-8")
    return "scr-" + hashlib.sha256(material).hexdigest()[:16]


def safe_evidence(rule: str, evidence_kind: str, match: re.Match[str]) -> str:
    if evidence_kind == "private-key":
        return "private key block marker present"
    if evidence_kind == "provider-token":
        return f"{rule} value <redacted>"
    if evidence_kind == "authorization":
        return "authorization bearer value <redacted>"
    if evidence_kind == "database-uri":
        return "database URI contains embedded credentials <redacted>"
    if evidence_kind == "assignment":
        return f"{match.group(1)}=<redacted>"
    return "credential-like value <redacted>"


def overlaps(span: tuple[int, int], spans: list[tuple[int, int]]) -> bool:
    start, end = span
    return any(start < other_end and other_start < end for other_start, other_end in spans)


def scan_line(rel_path: str, line_number: int, line: str) -> list[Finding]:
    candidates: list[tuple[int, tuple[int, int], Finding]] = []
    specific_spans: list[tuple[int, int]] = []

    # Collect specific rules first so generic assignments can defer to them.
    for rule_name, pattern, severity, confidence, evidence_kind, priority in PATTERNS:
        if rule_name == "generic_assignment":
            continue
        for match in pattern.finditer(line):
            span = match.span()
            specific_spans.append(span)
            candidates.append((
                priority,
                span,
                Finding(
                    id=finding_id(rel_path, line_number, rule_name, match.start()),
                    path=rel_path,
                    line=line_number,
                    severity=severity,
                    confidence=confidence,
                    rule=rule_name,
                    evidence=safe_evidence(rule_name, evidence_kind, match),
                ),
            ))

    generic = next(item for item in PATTERNS if item[0] == "generic_assignment")
    rule_name, pattern, severity, confidence, evidence_kind, priority = generic
    for match in pattern.finditer(line):
        value = match.group(2)
        if is_probably_synthetic(value) or overlaps(match.span(), specific_spans):
            continue
        candidates.append((
            priority,
            match.span(),
            Finding(
                id=finding_id(rel_path, line_number, rule_name, match.start()),
                path=rel_path,
                line=line_number,
                severity=severity,
                confidence=confidence,
                rule=rule_name,
                evidence=safe_evidence(rule_name, evidence_kind, match),
            ),
        ))

    accepted: list[tuple[int, tuple[int, int], Finding]] = []
    for candidate in sorted(candidates, key=lambda item: (item[0], item[1][0], item[2].rule, item[2].id)):
        _, span, _ = candidate
        if any(overlaps(span, [existing_span]) for _, existing_span, _ in accepted):
            continue
        accepted.append(candidate)

    return [item[2] for item in accepted]


def iter_candidates(root: Path, root_is_file: bool, on_skip=None) -> Iterable[Path]:
    if root_is_file:
        yield root
        return

    def report_walk_error(error: OSError) -> None:
        if on_skip is not None:
            on_skip(relative_walk_error_path(error.filename, root), "read-error")

    for current_root, dirnames, filenames in os.walk(
        root, topdown=True, onerror=report_walk_error, followlinks=False,
    ):
        base = Path(current_root)
        walkable_dirs = []
        for dirname in sorted(dirnames):
            if dirname in IGNORE_DIRS:
                continue
            path = base / dirname
            rel_path = relative_name(path, root, False)
            try:
                path_info = path.lstat()
            except OSError:
                if on_skip is not None:
                    on_skip(rel_path, "read-error")
                continue
            if is_link_or_reparse(path_info):
                if on_skip is not None:
                    on_skip(rel_path, "symlink")
                continue
            if stat.S_ISDIR(path_info.st_mode):
                walkable_dirs.append(dirname)
            elif on_skip is not None:
                on_skip(rel_path, "unsupported-type")
        dirnames[:] = walkable_dirs
        for filename in sorted(filenames):
            path = base / filename
            if is_text_file(path):
                yield path
                continue
            try:
                path_info = path.lstat()
            except OSError:
                if on_skip is not None:
                    on_skip(relative_name(path, root, False), "read-error")
                continue
            mode = path_info.st_mode
            if not stat.S_ISREG(mode) and not stat.S_ISDIR(mode) and not stat.S_ISLNK(mode):
                yield path


def read_regular_text(path: Path, max_file_bytes: int) -> tuple[str | None, str | None]:
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError:
        try:
            mode = path.lstat().st_mode
        except OSError:
            return None, "read-error"
        if stat.S_ISLNK(mode):
            return None, "symlink"
        if not stat.S_ISREG(mode):
            return None, "unsupported-type"
        return None, "read-error"

    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode):
            return None, "unsupported-type"
        if info.st_size > max_file_bytes:
            return None, "too-large"
        with os.fdopen(descriptor, "rb") as handle:
            descriptor = -1
            content = handle.read(max_file_bytes + 1)
        if len(content) > max_file_bytes:
            return None, "too-large"
        return content.decode("utf-8", errors="ignore"), None
    except OSError:
        return None, "read-error"
    finally:
        if descriptor >= 0:
            try:
                os.close(descriptor)
            except OSError:
                pass


def scan_target(root: Path, *, max_file_bytes: int) -> dict:
    root = Path(root)
    findings: list[Finding] = []
    skipped: dict[tuple[str, str], Skipped] = {}
    scanned = 0

    def record_skip(rel_path: str, reason: str) -> None:
        skipped[(rel_path, reason)] = Skipped(rel_path, reason)

    try:
        root_info = root.lstat()
    except OSError:
        record_skip(root.name or ".", "read-error")
        candidates: Iterable[Path] = ()
    else:
        if is_link_or_reparse(root_info):
            record_skip(root.name or ".", "symlink")
            candidates = ()
        else:
            root_is_file = not stat.S_ISDIR(root_info.st_mode)
            candidates = iter_candidates(root, root_is_file, record_skip)

    seen_candidates: set[str] = set()
    for path in candidates:
        rel_path = relative_name(path, root, root_is_file)
        if rel_path in seen_candidates:
            continue
        seen_candidates.add(rel_path)

        try:
            path_info = path.lstat()
        except OSError:
            record_skip(rel_path, "read-error")
            continue
        mode = path_info.st_mode
        if is_link_or_reparse(path_info):
            record_skip(rel_path, "symlink")
            continue
        if not stat.S_ISREG(mode):
            record_skip(rel_path, "unsupported-type")
            continue
        if root_is_file and not is_text_file(path):
            record_skip(rel_path, "unsupported-type")
            continue
        if path_info.st_size > max_file_bytes:
            record_skip(rel_path, "too-large")
            continue
        content, reason = read_regular_text(path, max_file_bytes)
        if reason is not None:
            record_skip(rel_path, reason)
            continue

        scanned += 1
        for line_number, line in enumerate(content.splitlines(), start=1):
            findings.extend(scan_line(rel_path, line_number, line))

    deduped: dict[str, Finding] = {finding.id: finding for finding in findings}
    canonical_findings = sorted(
        deduped.values(),
        key=lambda item: (SEVERITY_ORDER[item.severity], item.path, item.line, item.rule, item.id),
    )
    canonical_skipped = sorted(skipped.values(), key=lambda item: (item.path, item.reason))
    summary = {
        severity: sum(1 for finding in canonical_findings if finding.severity == severity)
        for severity in ("critical", "high", "medium", "low")
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "status": "partial" if canonical_skipped else "complete",
        "target": str(root),
        "summary": summary,
        "scan_stats": {
            "files_considered": scanned + len(canonical_skipped),
            "files_scanned": scanned,
            "files_skipped": len(canonical_skipped),
            "findings": len(canonical_findings),
        },
        "skipped": [asdict(item) for item in canonical_skipped],
        "findings": [asdict(item) for item in canonical_findings],
    }


def render_text(payload: dict) -> str:
    lines = [f"Target: {payload['target']}", f"Status: {payload['status']}", "Summary (detector hints):"]
    for severity in ("critical", "high", "medium", "low"):
        lines.append(f"  {severity}: {payload['summary'][severity]}")
    stats = payload["scan_stats"]
    lines.append(f"Coverage: considered={stats['files_considered']} scanned={stats['files_scanned']} skipped={stats['files_skipped']}")
    if payload["skipped"]:
        lines.append("Skipped:")
        for item in payload["skipped"]:
            lines.append(f"- {item['path']}: {item['reason']}")
    lines.append("Findings:")
    if not payload["findings"]:
        lines.append("- none in supported scanned text coverage")
    else:
        for finding in payload["findings"]:
            lines.append(f"- [{finding['severity']}/{finding['confidence']}] {finding['path']}:{finding['line']} {finding['rule']} ({finding['id']}): {finding['evidence']}")
    return "\n".join(lines) + "\n"


def atomic_write(path: Path, text: str, *, input_root: Path) -> None:
    path = path.expanduser()
    if path.exists() and path.is_symlink():
        raise ValueError(f"Refusing symbolic-link output path: {path}")
    if input_root.is_file():
        try:
            if path.resolve(strict=False) == input_root.resolve(strict=True):
                raise ValueError("Output path aliases the input file")
        except OSError as exc:
            raise ValueError(f"Could not resolve output/input path safely: {exc}") from exc
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text); handle.flush(); os.fsync(handle.fileno())
        os.replace(temp_name, path)
    except Exception:
        try: os.unlink(temp_name)
        except OSError: pass
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", help="File or directory to scan")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    parser.add_argument("--output", help="Optional output file written atomically")
    parser.add_argument("--max-file-bytes", type=int, default=DEFAULT_MAX_FILE_BYTES, help=f"Maximum candidate file size to scan (default: {DEFAULT_MAX_FILE_BYTES})")
    args = parser.parse_args()
    if args.max_file_bytes < 1:
        parser.error("--max-file-bytes must be >= 1")
    authored_root = Path(args.path).expanduser()
    try:
        authored_is_link = is_link_or_reparse(authored_root.lstat())
    except OSError:
        authored_is_link = False
    if authored_is_link:
        parser.error(f"Refusing symbolic-link input target (symbolic links and reparse points are not scanned): {authored_root}")
    if not authored_root.exists(): parser.error(f"Path does not exist: {authored_root}")
    root = authored_root.resolve()
    payload = scan_target(root, max_file_bytes=args.max_file_bytes)
    rendered = json.dumps(payload, indent=2, sort_keys=True) + "\n" if args.format == "json" else render_text(payload)
    if args.output:
        try: atomic_write(Path(args.output), rendered, input_root=root)
        except ValueError as exc: parser.error(str(exc))
        except OSError as exc: parser.error(f"Could not write output safely: {exc}")
    else:
        sys.stdout.write(rendered); sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
