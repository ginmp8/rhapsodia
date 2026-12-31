#!/usr/bin/env python3
"""Read-only, bounded parser for explicitly supplied Codex/Copilot native-execution JSONL traces.

Host event-shape mapping lives only in this adapter.  The output is a neutral
observation summary: host, mode, parent identity, worker axes/native executor
identities, trace references/digests, output digests, pinned input identity and
status.  It never emits raw prompts, opaque trace reasons, tool arguments or
credentials.  Validation of a supplied trace shape and digests is NOT
cryptographic authenticity or independent runtime proof; direct mode is an
observation of zero native starts, never a fabricated worker.

Digest scope:
- Codex worker trace sha256 = SHA256 of the full raw child JSONL file bytes.
  Output sha256 = SHA256 of the exact final assistant output_text string UTF-8.
- Copilot trace sha256 = SHA256 of the exact raw selected parent JSONL event
  lines (any line whose toolCallId is a task or read_agent tool ID) in file
  order, followed by each read_agent output string UTF-8 in task dispatch order.
  Per-worker Copilot trace sha256 uses that worker's task/read tool IDs and its
  output string with the same rule.  Output sha256 = SHA256 of the exact read
  output string UTF-8.

Status: verified (composed evidence complete), observed (direct zero-native-start
observation only), partial (composed evidence incomplete), blocked (invalid,
duplicate, failed, mismatched or unavailable evidence).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import uuid
from pathlib import Path
from typing import Any

SCHEMA = "native-execution-observation/v1"
NON_CLAIM = (
    "Validating supplied JSONL event shape, IDs and hashes is not cryptographic "
    "authenticity or independent proof of host runtime execution; direct mode is "
    "an observation only."
)
DEFAULT_MAX_BYTES = 8 * 1024 * 1024
DEFAULT_MAX_LINES = 50_000
DEFAULT_MAX_LINE_BYTES = 1024 * 1024
MAX_JSON_DEPTH = 128
UUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
AGENT_ID_RE = re.compile(
    r"agent[_-]?id[\"']?\s*[:=]\s*[\"']?([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})", re.IGNORECASE
)
AXIS_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,63}")
HEX_RE = re.compile(r"[0-9a-f]{64}")
PARTIAL_REASONS = {
    "missing_workers",
    "missing_child_trace",
    "missing_wait",
    "missing_task_complete",
    "missing_final_output",
    "missing_subagent_start",
    "missing_subagent_completed",
    "missing_task_completion",
    "missing_read_agent",
    "missing_read_completion",
    "missing_read_output",
}


class InputError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _reject_duplicate_json_keys(pairs: list[tuple[str, Any]]) -> dict:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_json_key")
        result[key] = value
    return result


def _reject_json_constant(_value: str) -> None:
    raise ValueError("invalid_json_number")


def _finite_json_float(value: str) -> float:
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValueError("invalid_json_number")
    return parsed


def _strict_json_loads(value: str) -> Any:
    depth = 0
    in_string = False
    escaped = False
    for char in value:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char in "[{":
            depth += 1
            if depth > MAX_JSON_DEPTH:
                raise ValueError("json_depth_exceeded")
        elif char in "]}":
            depth -= 1
    return json.loads(
        value,
        object_pairs_hook=_reject_duplicate_json_keys,
        parse_constant=_reject_json_constant,
        parse_float=_finite_json_float,
    )


def _as_dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _json_structurally_equal(left: Any, right: Any) -> bool:
    """Compare parsed JSON values without Python's bool/number coercions."""
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(
            _json_structurally_equal(left[key], right[key]) for key in left
        )
    if isinstance(left, list):
        return len(left) == len(right) and all(
            _json_structurally_equal(a, b) for a, b in zip(left, right)
        )
    return left == right


def _dig(obj: Any, *keys: str) -> Any:
    cur = obj
    for key in keys:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(key)
    return cur


def _clean_text(value: Any, max_len: int = 256) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text or len(text) > max_len or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in text):
        return None
    return text


def _is_uuid(value: Any) -> bool:
    if not isinstance(value, str) or not UUID_RE.fullmatch(value):
        return False
    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return True


def _extract_uuids(text: str) -> list[str]:
    return list(dict.fromkeys(UUID_RE.findall(text)))


def _normalize_pin(raw: Any) -> tuple[str | None, str | None]:
    if raw is None:
        return None, "missing_input_digest"
    if not isinstance(raw, str):
        return None, "invalid_input_digest"
    pin = raw.strip().lower()
    if not HEX_RE.fullmatch(pin):
        return None, "invalid_input_digest"
    return pin, None


def _normalize_axis_map(raw: Any) -> tuple[dict[str, str] | None, str | None]:
    if not isinstance(raw, str) or not raw.strip():
        return None, "invalid_axis_map"
    try:
        value = _strict_json_loads(raw)
    except (ValueError, RecursionError):
        return None, "invalid_axis_map"
    if not isinstance(value, dict) or not value:
        return None, "invalid_axis_map"
    mapping: dict[str, str] = {}
    for key, axis in value.items():
        clean_key = _clean_text(key)
        clean_axis = _clean_text(axis)
        if (clean_key is None or clean_axis is None
                or not AXIS_RE.fullmatch(clean_axis) or clean_key in mapping):
            return None, "invalid_axis_map"
        mapping[clean_key] = clean_axis
    return mapping, None


def read_bounded_jsonl(path_text: Any, max_bytes: int, max_lines: int,
                       max_line_bytes: int, prefix: str) -> tuple[bytes, list[tuple[int, bytes, dict]]]:
    if not isinstance(path_text, str) or not path_text.strip():
        raise InputError(prefix + "missing_path")
    path = Path(path_text)
    try:
        if not path.is_file():
            raise InputError(prefix + "unreadable")
        with path.open("rb") as handle:
            raw = handle.read(max_bytes + 1)
    except InputError:
        raise
    except OSError:
        raise InputError(prefix + "unreadable") from None
    if len(raw) > max_bytes:
        raise InputError(prefix + "bound_exceeded")
    raw_lines = raw.splitlines(keepends=True)
    if len(raw_lines) > max_lines:
        raise InputError(prefix + "bound_exceeded")
    entries: list[tuple[int, bytes, dict]] = []
    for idx, raw_line in enumerate(raw_lines):
        if len(raw_line) > max_line_bytes:
            raise InputError(prefix + "bound_exceeded")
        try:
            text = raw_line.decode("utf-8")
        except UnicodeDecodeError:
            raise InputError(prefix + "invalid_utf8") from None
        if not text.strip():
            continue
        try:
            event = _strict_json_loads(text)
        except (ValueError, RecursionError):
            raise InputError(prefix + "invalid_jsonl") from None
        if not isinstance(event, dict):
            raise InputError(prefix + "invalid_jsonl")
        if "type" in event and not isinstance(event["type"], str):
            raise InputError(prefix + "invalid_jsonl")
        entries.append((idx, raw_line, event))
    return raw, entries


def _worker(axis: str | None, kind: str, native_id: str | None, trace_ref: str | None,
            trace_sha: str | None, output_sha: str | None, input_match: bool | None,
            status: str) -> dict:
    return {
        "axis": axis,
        "native_executor": {"kind": kind, "id": native_id},
        "trace": {"ref": trace_ref, "sha256": trace_sha},
        "output": {"sha256": output_sha},
        "input_match": input_match,
        "status": status,
    }


def _report(host: str | None, mode: str, parent_id: str | None, pin: str | None,
            workers: list[dict], reasons: list[str], trace: dict,
            input_matched: int, session_format: str | None = None) -> dict:
    unique_reasons = sorted(set(reasons))
    if unique_reasons:
        status = "partial" if all(code in PARTIAL_REASONS for code in unique_reasons) else "blocked"
    elif mode == "direct":
        status = "observed"
    elif mode == "composed":
        status = "verified"
    else:
        status = "blocked"
    report = {
        "schema": SCHEMA,
        "host": host,
        "mode": mode,
        "parent": {"id": parent_id},
        "input": {"sha256": pin, "matched_workers": input_matched},
        "axes": [w["axis"] for w in workers if w.get("axis") is not None],
        "workers": workers,
        "trace": trace,
        "status": status,
        "reasons": unique_reasons,
        "evidence_label": "supplied-trace",
        "non_claim": NON_CLAIM,
    }
    if mode == "direct":
        report["observation"] = "zero native starts observed; no worker fabricated; observation only"
    if session_format is not None:
        report["session_format"] = session_format
    return report


def _base_trace(ref: str | None, digest: str | None = None) -> dict:
    return {"ref": ref, "sha256": digest}


def _codex_collab_item(event: dict) -> dict | None:
    if event.get("type") != "item.completed":
        return None
    item = event.get("item")
    if not isinstance(item, dict):
        item = _dig(event, "payload", "item")
    if not isinstance(item, dict) or item.get("type") != "collab_tool_call":
        return None
    return item


def _id_list(item: dict) -> list | None:
    for key in ("receiver_thread_ids", "thread_ids"):
        if isinstance(item.get(key), list):
            return item[key]
    arguments = item.get("arguments")
    if isinstance(arguments, dict):
        for key in ("receiver_thread_ids", "thread_ids", "ids"):
            if isinstance(arguments.get(key), list):
                return arguments[key]
    return None


def _copilot_data(event: dict) -> dict:
    return _as_dict(event.get("data"))


def _copilot_field(event: dict, key: str) -> Any:
    data = _copilot_data(event)
    value = data.get(key)
    if value is None:
        value = event.get(key)
    return value


def _copilot_tool_name(event: dict) -> Any:
    return _copilot_field(event, "toolName")


def _copilot_tool_call_id(event: dict) -> Any:
    return _copilot_field(event, "toolCallId")


def _copilot_result(event: dict) -> Any:
    data = _copilot_data(event)
    if isinstance(data.get("result"), dict):
        return data["result"]
    return event.get("result")


def _copilot_content(event: dict) -> Any:
    result = _copilot_result(event)
    return result.get("content") if isinstance(result, dict) else None


def _copilot_failed(event: dict) -> bool:
    event_type = event.get("type")
    if isinstance(event_type, str):
        lowered = event_type.lower()
        if lowered in {"error", "subagent.failed", "tool.execution_failed", "turn.failed"}:
            return True
        if "failed" in lowered or lowered.endswith(".error"):
            return True
    data = _copilot_data(event)
    for obj in (event, data):
        if obj.get("error"):
            return True
        status = obj.get("status")
        if isinstance(status, str) and status.lower() in {"failed", "error", "cancelled", "canceled"}:
            return True
        if obj.get("success") is False:
            return True
    result = _copilot_result(event)
    if isinstance(result, dict):
        if result.get("isError") or result.get("error") or result.get("success") is False:
            return True
        status = result.get("status")
        if isinstance(status, str) and status.lower() in {"failed", "error", "cancelled", "canceled"}:
            return True
    return False


def _codex_failed(event: dict) -> bool:
    event_type = event.get("type")
    if isinstance(event_type, str) and ("failed" in event_type.lower() or event_type == "error"):
        return True
    payload = _as_dict(event.get("payload"))
    payload_type = payload.get("type")
    if isinstance(payload_type, str) and ("failed" in payload_type.lower() or payload_type == "error"):
        return True
    for obj in (event, payload):
        status = obj.get("status")
        if isinstance(status, str) and status.lower() in {"failed", "error", "cancelled", "canceled"}:
            return True
    return False


def _has_copilot_signature(entries: list[tuple[int, bytes, dict]]) -> bool:
    for _, _, event in entries:
        event_type = event.get("type")
        if event_type in {"tool.execution_start", "tool.execution_complete",
                          "subagent.started", "subagent.completed", "subagent.failed"}:
            return True
        if event_type in {"session.start", "result"} or event_type == "session":
            if event_type in {"session.start", "result"}:
                if "sessionId" in _copilot_data(event) or "sessionId" in event:
                    return True
            else:
                result = event.get("result")
                if isinstance(result, dict) and "sessionId" in result:
                    return True
                if "sessionId" in _as_dict(_copilot_data(event).get("result")):
                    return True
    return False


def _has_codex_signature(entries: list[tuple[int, bytes, dict]]) -> bool:
    for _, _, event in entries:
        if event.get("type") in {"thread.started", "session_meta"}:
            return True
        if _codex_collab_item(event) is not None:
            return True
    return False


def _parse_codex(args: argparse.Namespace, pin: str) -> dict:
    ref = args.parent
    try:
        raw_parent, entries = read_bounded_jsonl(
            args.parent, args.max_bytes, args.max_lines, args.max_line_bytes, "parent_"
        )
    except InputError as exc:
        return _report("codex", "unknown", None, pin, [], [exc.code], _base_trace(ref), 0)
    parent_trace_sha = _sha256(raw_parent)
    parent_session_payload = None
    parent_session_trace = None
    parent_reasons: list[str] = []
    if args.parent_session is not None:
        try:
            raw_session, session_entries = read_bounded_jsonl(
                args.parent_session, args.max_bytes, args.max_lines,
                args.max_line_bytes, "parent_session_"
            )
        except InputError as exc:
            report = _report("codex", "unknown", None, pin, [], [exc.code],
                             _base_trace(ref, parent_trace_sha), 0)
            report["parent_session_trace"] = _base_trace(args.parent_session)
            return report
        parent_session_trace = _base_trace(args.parent_session, _sha256(raw_session))
        try:
            aliases = {Path(args.parent).resolve(), Path(args.parent_session).resolve()}
        except (OSError, RuntimeError):
            aliases = {Path(args.parent), Path(args.parent_session)}
        if len(aliases) != 2:
            parent_reasons.append("aliased_parent_session_trace")
        if _has_copilot_signature(session_entries):
            parent_reasons.append("wrong_host")
        session_metas = [(idx, event) for idx, _, event in session_entries
                         if event.get("type") == "session_meta"]
        if not session_metas:
            parent_reasons.append("missing_parent_session_meta")
        elif len(session_metas) != 1:
            parent_reasons.append("duplicate_parent_session_meta")
        elif session_metas[0][0] != 0:
            parent_reasons.append("invalid_parent_session_meta")
        else:
            parent_session_payload = session_metas[0][1].get("payload")
    parent_session_metas = [
        (idx, event) for idx, _, event in entries if event.get("type") == "session_meta"
    ]
    if _has_copilot_signature(entries):
        report = _report("codex", "unknown", None, pin, [], ["wrong_host"],
                         _base_trace(ref, parent_trace_sha), 0)
        if parent_session_trace is not None:
            report["parent_session_trace"] = parent_session_trace
        return report

    started: list[tuple[int, Any]] = []
    for idx, _, event in entries:
        if event.get("type") != "thread.started":
            continue
        candidates = [v for v in (event.get("thread_id"), _dig(event, "payload", "thread_id")) if v is not None]
        started.append((idx, candidates))
    if args.parent_session is not None and parent_session_metas:
        parent_reasons.append("conflicting_parent_session_meta")
    if not started and parent_session_payload is None and args.parent_session is None:
        parent_reasons.append("missing_parent_id")
        return _report("codex", "unknown", None, pin, [], parent_reasons,
                       _base_trace(ref, parent_trace_sha), 0)
    if len(started) > 1:
        parent_reasons.append("duplicate_parent")
    first_values = started[0][1] if started else []
    if not first_values:
        parent_reasons.append("missing_parent_id")
        parent_id = None
    elif any(not isinstance(value, str) for value in first_values):
        parent_reasons.append("invalid_parent_id")
        parent_id = None
    elif len(set(first_values)) > 1:
        parent_reasons.append("conflicting_parent_id")
        parent_id = None
    else:
        parent_id = first_values[0]
        if not _is_uuid(parent_id):
            parent_reasons.append("invalid_parent_id")
            parent_id = None
    if args.parent_session is not None:
        if not isinstance(parent_session_payload, dict):
            if "missing_parent_session_meta" not in parent_reasons and "duplicate_parent_session_meta" not in parent_reasons:
                parent_reasons.append("invalid_parent_session_meta")
        elif not _is_uuid(parent_session_payload.get("id")):
            parent_reasons.append("invalid_parent_session_meta")
        elif parent_id is not None and parent_session_payload.get("id") != parent_id:
            parent_reasons.append("mismatched_parent_session_meta")
        elif parent_id is None:
            parent_id = parent_session_payload.get("id")
    if args.parent_session is None and parent_id is not None and parent_session_metas:
        if len(parent_session_metas) != 1:
            parent_reasons.append("duplicate_parent_session_meta")
        else:
            parent_payload = parent_session_metas[0][1].get("payload")
            if not isinstance(parent_payload, dict):
                parent_reasons.append("invalid_parent_session_meta")
            elif (not _is_uuid(parent_payload.get("id"))
                  or parent_payload.get("id") != parent_id):
                parent_reasons.append("mismatched_parent_session_meta")
    if parent_reasons:
        report = _report("codex", "unknown", parent_id, pin, [], parent_reasons,
                         _base_trace(ref, parent_trace_sha), 0)
        if parent_session_trace is not None:
            report["parent_session_trace"] = parent_session_trace
        return report

    reasons: list[str] = []
    spawns: list[tuple[int, str]] = []
    spawned: set[str] = set()
    waits: list[tuple[int, list[str]]] = []
    for idx, _, event in entries:
        item = _codex_collab_item(event)
        if item is None:
            continue
        tool = item.get("tool")
        if _codex_failed(event) or _codex_failed(item):
            reasons.append("failed_worker")
        if tool == "spawn_agent":
            ids = _id_list(item)
            if not isinstance(ids, list) or not ids:
                reasons.append("missing_receiver_ids")
                continue
            for thread_id in ids:
                if not _is_uuid(thread_id):
                    reasons.append("invalid_uuid")
                    continue
                if thread_id in spawned:
                    reasons.append("duplicate_worker")
                    continue
                spawned.add(thread_id)
                spawns.append((idx, thread_id))
        elif tool == "wait":
            ids = _id_list(item)
            if not isinstance(ids, list):
                reasons.append("invalid_wait")
                continue
            wait_ids: list[str] = []
            for thread_id in ids:
                if not _is_uuid(thread_id):
                    reasons.append("invalid_uuid")
                    continue
                wait_ids.append(thread_id)
            waits.append((idx, wait_ids))

    for _, wait_ids in waits:
        for thread_id in wait_ids:
            if thread_id not in spawned:
                reasons.append("unknown_wait_target")
                break

    if not spawns:
        if waits:
            reasons.append("unsolicited_wait")
        if args.mode == "composed":
            reasons.append("missing_dispatch")
        if args.child:
            reasons.append("unexpected_child_trace")
        report = _report("codex", "direct", parent_id, pin, [], reasons,
                         _base_trace(ref, parent_trace_sha), 0)
        if parent_session_trace is not None:
            report["parent_session_trace"] = parent_session_trace
        return report

    if args.mode == "direct":
        reasons.append("unexpected_spawn")
    first_wait_idx = min((idx for idx, _ in waits), default=None)
    if first_wait_idx is None:
        reasons.append("missing_wait")
    else:
        if any(idx > first_wait_idx for idx, _ in spawns):
            reasons.append("dispatch_after_wait")
        for spawn_idx, thread_id in spawns:
            if not any(idx > spawn_idx and (not ids or thread_id in ids) for idx, ids in waits):
                reasons.append("missing_wait")

    expected = args.expected_workers
    if len(spawns) < expected:
        reasons.append("missing_workers")
    elif len(spawns) > expected:
        reasons.append("unexpected_workers")
    if args.axis_map is None:
        reasons.append("missing_axis_map")
    elif len(args.axis_map) != expected:
        reasons.append("axis_map_count_mismatch")
    child_paths = list(args.child)
    if len(child_paths) > expected:
        reasons.append("unexpected_child_trace")
    elif len(child_paths) < max(expected, len(spawns)):
        reasons.append("missing_child_trace")

    children: dict[str, dict] = {}
    child_axes: set[str] = set()
    for child_path in child_paths:
        if args.parent_session is not None:
            try:
                if Path(child_path).resolve() in {Path(args.parent).resolve(), Path(args.parent_session).resolve()}:
                    reasons.append("aliased_parent_session_trace")
                    continue
            except (OSError, RuntimeError):
                reasons.append("invalid_parent_session_trace")
                continue
        try:
            raw_child, child_entries = read_bounded_jsonl(
                child_path, args.max_bytes, args.max_lines, args.max_line_bytes, "child_"
            )
        except InputError as exc:
            reasons.append(exc.code)
            continue
        if _has_copilot_signature(child_entries):
            reasons.append("wrong_host")
            continue
        metas = [(idx, event) for idx, _, event in child_entries if event.get("type") == "session_meta"]
        if not metas:
            reasons.append("missing_session_meta")
            continue
        if len(metas) > 2:
            reasons.append("duplicate_session_meta")
            continue
        payload_value = metas[0][1].get("payload")
        if not isinstance(payload_value, dict):
            reasons.append("invalid_child_metadata")
            continue
        payload = payload_value
        child_id = payload.get("id")
        if not _is_uuid(child_id):
            reasons.append("invalid_child_id")
            continue
        inherited_parent_meta = len(metas) == 2
        if child_id == parent_id:
            reasons.append("child_matches_parent")
            continue
        spawn_meta = _dig(payload, "source", "subagent", "thread_spawn")
        parent_links = [v for v in (_dig(spawn_meta, "parent_thread_id"),
                                    payload.get("parent_thread_id")) if v is not None]
        if not parent_links:
            reasons.append("missing_parent_link")
            continue
        if any(value != parent_links[0] for value in parent_links[1:]):
            reasons.append("conflicting_parent_link")
            if inherited_parent_meta:
                continue
        parent_link = parent_links[0]
        if not _is_uuid(parent_link):
            reasons.append("invalid_parent_link")
            continue
        if parent_link != parent_id:
            reasons.append("cross_parent")
            if inherited_parent_meta:
                continue
        path_values = [v for v in (payload.get("agent_path"), _dig(spawn_meta, "agent_path"))
                       if v is not None]
        if any(value != path_values[0] for value in path_values[1:]):
            reasons.append("conflicting_agent_path")
            if inherited_parent_meta:
                continue
        agent_path = path_values[0] if path_values else None
        if args.axis_map is None:
            continue
        axis = args.axis_map.get(agent_path) if isinstance(agent_path, str) else None
        if axis is None:
            reasons.append("invalid_agent_path")
            continue

        if inherited_parent_meta:
            # Compare the inherited payload only; outer record timestamps differ,
            # while the worker trace digest below remains over the full raw JSONL.
            if args.parent_session is None and not parent_session_metas:
                reasons.append("missing_parent_session_meta")
                continue
            if args.parent_session is None and len(parent_session_metas) != 1:
                reasons.append("duplicate_parent_session_meta")
                continue
            parent_payload = (parent_session_payload if args.parent_session is not None
                              else parent_session_metas[0][1].get("payload"))
            inherited_payload = metas[1][1].get("payload")
            if not isinstance(parent_payload, dict):
                reasons.append("invalid_parent_session_meta")
                continue
            if not _is_uuid(parent_payload.get("id")) or parent_payload.get("id") != parent_id:
                reasons.append("mismatched_parent_session_meta")
                continue
            if (not isinstance(inherited_payload, dict)
                    or not _json_structurally_equal(inherited_payload, parent_payload)):
                reasons.append("unrelated_session_meta")
                continue

        if child_id in children:
            reasons.append("duplicate_worker")
            continue
        if child_id not in spawned:
            reasons.append("unknown_child")
            if inherited_parent_meta:
                continue
        if axis in child_axes:
            reasons.append("duplicate_axis")
            if inherited_parent_meta:
                continue
        child_axes.add(axis)

        failed = any(_codex_failed(event) for _, _, event in child_entries)
        if failed:
            reasons.append("failed_worker")
        completes = [(idx, event) for idx, _, event in child_entries
                     if event.get("type") == "event_msg" and _dig(event, "payload", "type") == "task_complete"]
        if not completes:
            reasons.append("missing_task_complete")
        elif len(completes) > 1:
            reasons.append("duplicate_task_complete")
        assistant_outputs: list[str] = []
        for _, _, event in child_entries:
            if event.get("type") != "response_item":
                continue
            payload_ev = _as_dict(event.get("payload"))
            if payload_ev.get("type") != "message" or payload_ev.get("role") != "assistant":
                continue
            content = payload_ev.get("content")
            texts: list[str] = []
            if isinstance(content, list):
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "output_text" and isinstance(part.get("text"), str):
                        texts.append(part["text"])
            elif isinstance(content, str):
                texts.append(content)
            if texts:
                assistant_outputs.append("".join(texts))
        final_output = assistant_outputs[-1] if assistant_outputs else None
        if final_output is None:
            reasons.append("missing_final_output")
            output_sha = None
            input_match = None
        else:
            output_sha = _sha256(final_output.encode("utf-8"))
            input_match = pin in final_output
            if not input_match:
                reasons.append("input_digest_mismatch")
        child_ok = (final_output is not None and len(completes) == 1 and not failed
                    and parent_link == parent_id and child_id in spawned and input_match is True)
        worker_status = "failed" if failed else ("complete" if child_ok else "incomplete")
        children[child_id] = {
            "axis": axis,
            "native_executor": child_id,
            "trace_ref": child_path,
            "trace_sha": _sha256(raw_child),
            "output_sha": output_sha,
            "input_match": input_match,
            "status": worker_status,
        }

    workers: list[dict] = []
    for _, thread_id in spawns:
        child = children.get(thread_id)
        if child is None:
            reasons.append("missing_child_trace")
            continue
        workers.append(_worker(
            child["axis"], "thread", child["native_executor"], child["trace_ref"],
            child["trace_sha"], child["output_sha"], child["input_match"], child["status"]
        ))
    matched = sum(1 for worker in workers if worker["input_match"] is True)
    report = _report("codex", "composed", parent_id, pin, workers, reasons,
                     _base_trace(ref, parent_trace_sha), matched)
    if parent_session_trace is not None:
        report["parent_session_trace"] = parent_session_trace
    return report


def _selected_lines(entries: list[tuple[int, bytes, dict]], ids: set[str]) -> list[bytes]:
    selected: list[bytes] = []
    for _, raw_line, event in entries:
        tool_call_id = _copilot_tool_call_id(event)
        if isinstance(tool_call_id, str) and tool_call_id in ids:
            selected.append(raw_line)
    return selected


def _copilot_trace_sha(entries: list[tuple[int, bytes, dict]], ids: set[str],
                       outputs: list[str | None]) -> str:
    hasher = hashlib.sha256()
    for raw_line in _selected_lines(entries, ids):
        hasher.update(raw_line)
    for output in outputs:
        if output is not None:
            hasher.update(output.encode("utf-8"))
    return hasher.hexdigest()


def _parse_copilot(args: argparse.Namespace, pin: str) -> dict:
    ref = args.parent
    try:
        raw_parent, entries = read_bounded_jsonl(
            args.parent, args.max_bytes, args.max_lines, args.max_line_bytes, "parent_"
        )
    except InputError as exc:
        return _report("copilot", "unknown", None, pin, [], [exc.code], _base_trace(ref), 0)
    parent_trace_sha = _sha256(raw_parent)
    if _has_codex_signature(entries):
        return _report("copilot", "unknown", None, pin, [], ["wrong_host"],
                       _base_trace(ref, parent_trace_sha), 0)

    has_actual = any(event.get("type") in {"session.start", "result"} for _, _, event in entries)
    has_legacy = any(event.get("type") == "session" for _, _, event in entries)
    session_format = "actual" if has_actual else ("legacy" if has_legacy else None)
    reasons: list[str] = []
    start_ids: list[Any] = []
    result_ids: list[Any] = []
    exit_codes: list[Any] = []
    legacy_ids: list[Any] = []
    task_starts: list[tuple[int, str]] = []
    task_start_idx: dict[str, int] = {}
    all_start_ids: set[str] = set()
    sub_starts: dict[str, tuple[int, str]] = {}
    sub_completes: dict[str, tuple[int, str]] = {}
    read_starts: list[tuple[int, str, str]] = []
    seen_read_agents: set[str] = set()
    completions: list[tuple[int, Any, Any, bool]] = []
    worker_failed = False
    failed_tools: list[tuple[str | None, str | None]] = []

    for idx, _, event in entries:
        event_type = event.get("type")
        lowered = event_type.lower() if isinstance(event_type, str) else ""
        if lowered == "tool.execution_failed":
            failed_tools.append((
                _clean_text(_copilot_tool_call_id(event)),
                _clean_text(_copilot_tool_name(event)),
            ))
        elif lowered in {"error", "subagent.failed", "turn.failed"}:
            worker_failed = True
        if event_type == "session.start":
            start_ids.append(_copilot_field(event, "sessionId"))
        elif event_type == "result":
            result_ids.append(_copilot_field(event, "sessionId"))
            exit_codes.append(_copilot_field(event, "exitCode"))
        elif event_type == "session":
            result = event.get("result")
            if not isinstance(result, dict):
                result = _as_dict(_copilot_data(event).get("result"))
            session_id = result.get("sessionId") if isinstance(result, dict) else None
            legacy_ids.append(session_id)
        elif event_type == "tool.execution_start":
            tool_name = _copilot_tool_name(event)
            tool_call_id = _clean_text(_copilot_tool_call_id(event))
            if tool_name == "task":
                if tool_call_id is None:
                    reasons.append("missing_tool_call_id")
                elif tool_call_id in all_start_ids:
                    reasons.append("duplicate_tool_call")
                else:
                    all_start_ids.add(tool_call_id)
                    task_starts.append((idx, tool_call_id))
                    task_start_idx[tool_call_id] = idx
            elif tool_name == "read_agent":
                arguments = _copilot_field(event, "arguments")
                agent_id = arguments.get("agent_id") if isinstance(arguments, dict) else None
                if tool_call_id is None:
                    reasons.append("missing_tool_call_id")
                elif not _is_uuid(agent_id):
                    reasons.append("invalid_agent_id")
                elif tool_call_id in all_start_ids:
                    reasons.append("duplicate_tool_call")
                else:
                    all_start_ids.add(tool_call_id)
                    if agent_id in seen_read_agents:
                        reasons.append("duplicate_read_agent")
                    seen_read_agents.add(agent_id)
                    read_starts.append((idx, tool_call_id, agent_id))
        elif event_type in {"subagent.started", "subagent.completed"}:
            if _copilot_failed(event):
                worker_failed = True
            tool_call_id = _clean_text(_copilot_tool_call_id(event))
            raw_axis = _clean_text(_copilot_field(event, "agentDisplayName"))
            if tool_call_id is None:
                reasons.append("missing_tool_call_id")
                continue
            if raw_axis is None:
                reasons.append("invalid_axis")
                continue
            target = sub_starts if event_type == "subagent.started" else sub_completes
            if tool_call_id in target:
                reasons.append("duplicate_subagent_start" if event_type == "subagent.started"
                               else "duplicate_subagent_completed")
            else:
                target[tool_call_id] = (idx, raw_axis)
        elif event_type == "tool.execution_complete":
            completions.append((idx, _clean_text(_copilot_tool_call_id(event)),
                                _copilot_content(event), _copilot_failed(event)))

    task_ids = {tcid for _, tcid in task_starts}
    read_ids = {tcid for _, tcid, _ in read_starts}
    any_failed = worker_failed
    for failed_id, failed_name in failed_tools:
        if (failed_id is not None and (failed_id in task_ids or failed_id in read_ids)) or (
            failed_id is None and failed_name is not None and failed_name.lower() in {"task", "read_agent"}
        ):
            any_failed = True
    if has_actual and has_legacy:
        reasons.append("mixed_session_format")
    if any_failed:
        reasons.append("failed_worker")

    if session_format == "actual":
        if not start_ids:
            reasons.append("missing_parent")
        elif len(start_ids) > 1:
            reasons.append("duplicate_parent")
        start_id = _clean_text(start_ids[0]) if start_ids else None
        parent_id = start_id if _is_uuid(start_id) else None
        if start_ids and parent_id is None:
            reasons.append("invalid_parent_id")
        if not result_ids:
            reasons.append("missing_result")
        elif len(result_ids) > 1:
            reasons.append("duplicate_result")
        else:
            result_id = _clean_text(result_ids[0])
            if start_id is not None and result_id != start_id:
                reasons.append("parent_mismatch")
            elif parent_id is None and not _is_uuid(result_id):
                reasons.append("invalid_parent_id")
            exit_code = exit_codes[0] if len(exit_codes) == 1 else None
            if isinstance(exit_code, bool) or not isinstance(exit_code, int):
                reasons.append("missing_exit_status")
            elif exit_code != 0:
                reasons.append("nonzero_exit")
    elif session_format == "legacy":
        if not legacy_ids:
            reasons.append("missing_parent")
        elif len(legacy_ids) > 1:
            reasons.append("duplicate_parent")
        parent_id = _clean_text(legacy_ids[0]) if legacy_ids else None
        if legacy_ids and parent_id is None:
            reasons.append("invalid_parent_id")
    else:
        reasons.append("missing_parent")
        parent_id = None
    if reasons:
        return _report("copilot", "unknown", parent_id, pin, [], reasons,
                       _base_trace(ref, parent_trace_sha), 0, session_format=session_format)

    has_task = bool(task_starts)
    has_sub = bool(sub_starts or sub_completes)
    has_read = bool(read_starts)
    if not has_task and not has_sub and not has_read:
        if args.mode == "composed":
            reasons.append("missing_dispatch")
        if args.child:
            reasons.append("unexpected_child_trace")
        return _report("copilot", "direct", parent_id, pin, [], reasons,
                       _base_trace(ref, parent_trace_sha), 0, session_format=session_format)
    if args.mode == "direct" and has_task:
        reasons.append("unexpected_spawn")
    if not has_task:
        reasons.append("missing_dispatch")
        return _report("copilot", "composed", parent_id, pin, [], reasons,
                       _base_trace(ref, parent_trace_sha), 0, session_format=session_format)

    expected = args.expected_workers
    if len(task_starts) < expected:
        reasons.append("missing_workers")
    elif len(task_starts) > expected:
        reasons.append("unexpected_workers")
    if args.axis_map is None:
        reasons.append("missing_axis_map")
    elif len(args.axis_map) != expected:
        reasons.append("axis_map_count_mismatch")

    for tcid in set(sub_starts) | set(sub_completes):
        if tcid not in task_ids:
            reasons.append("unknown_subagent")

    axes_seen: set[str] = set()
    task_axes: dict[str, str] = {}
    for _, tcid in task_starts:
        start_axis = sub_starts.get(tcid, (None, None))[1]
        complete_axis = sub_completes.get(tcid, (None, None))[1]
        if tcid not in sub_starts:
            reasons.append("missing_subagent_start")
        if tcid not in sub_completes:
            reasons.append("missing_subagent_completed")
        if start_axis is not None and complete_axis is not None and start_axis != complete_axis:
            reasons.append("axis_mismatch")
        raw_name = start_axis or complete_axis
        axis = None
        if raw_name is not None and args.axis_map is not None:
            axis = args.axis_map.get(raw_name)
            if axis is None:
                reasons.append("invalid_axis")
        if axis is not None:
            if axis in axes_seen:
                reasons.append("duplicate_axis")
            axes_seen.add(axis)
            task_axes[tcid] = axis

    task_agent: dict[str, str] = {}
    seen_agents: set[str] = set()
    for _, tcid in task_starts:
        matches = [item for item in completions if item[1] == tcid]
        if not matches:
            reasons.append("missing_task_completion")
            continue
        if len(matches) > 1:
            reasons.append("duplicate_tool_completion")
            continue
        comp_idx, _, content, failed = matches[0]
        if failed:
            any_failed = True
            reasons.append("failed_worker")
        if comp_idx < task_start_idx[tcid]:
            reasons.append("tool_order")
        if not isinstance(content, str):
            reasons.append("missing_agent_id")
            continue
        agent_id = None
        preferred = AGENT_ID_RE.search(content)
        if preferred:
            candidate = preferred.group(1)
            if _is_uuid(candidate):
                agent_id = candidate
        if agent_id is None:
            found = _extract_uuids(content)
            if not found:
                reasons.append("missing_agent_id")
                continue
            if len(found) > 1:
                reasons.append("ambiguous_agent_id")
                continue
            agent_id = found[0]
        if agent_id in seen_agents:
            reasons.append("duplicate_worker")
            continue
        seen_agents.add(agent_id)
        task_agent[tcid] = agent_id

    agent_to_read: dict[str, tuple[int, str]] = {}
    known_agents = set(task_agent.values())
    for idx, rtcid, agent_id in read_starts:
        if agent_id not in known_agents:
            reasons.append("unknown_read_agent")
            continue
        if agent_id in agent_to_read:
            reasons.append("duplicate_read_agent")
            continue
        agent_to_read[agent_id] = (idx, rtcid)
    for _, tcid in task_starts:
        agent_id = task_agent.get(tcid)
        if agent_id is not None and agent_id not in agent_to_read:
            reasons.append("missing_read_agent")
    if read_starts:
        first_read_idx = min(idx for idx, _, _ in read_starts)
        if any(idx > first_read_idx for idx, _ in task_starts):
            reasons.append("read_before_dispatch")

    outputs_by_agent: dict[str, str] = {}
    input_matches: dict[str, bool] = {}
    for agent_id, (read_idx, rtcid) in agent_to_read.items():
        matches = [item for item in completions if item[1] == rtcid]
        if not matches:
            reasons.append("missing_read_completion")
            continue
        if len(matches) > 1:
            reasons.append("duplicate_tool_completion")
            continue
        comp_idx, _, content, failed = matches[0]
        if failed:
            any_failed = True
            reasons.append("failed_worker")
        if comp_idx < read_idx:
            reasons.append("tool_order")
        if not isinstance(content, str):
            reasons.append("missing_read_output")
            continue
        outputs_by_agent[agent_id] = content
        matched = pin in content
        input_matches[agent_id] = matched
        if not matched:
            reasons.append("input_digest_mismatch")

    workers: list[dict] = []
    outputs_in_order: list[str | None] = []
    for _, tcid in task_starts:
        axis = task_axes.get(tcid)
        agent_id = task_agent.get(tcid)
        output = outputs_by_agent.get(agent_id) if agent_id is not None else None
        outputs_in_order.append(output)
        input_match = input_matches.get(agent_id) if agent_id is not None else None
        output_sha = _sha256(output.encode("utf-8")) if output is not None else None
        worker_ids = {tcid}
        if agent_id is not None and agent_id in agent_to_read:
            worker_ids.add(agent_to_read[agent_id][1])
        worker_trace_sha = (_copilot_trace_sha(entries, worker_ids, [output])
                            if output is not None else None)
        complete = (axis is not None and agent_id is not None and output is not None
                    and input_match is True and not any_failed)
        status = "complete" if complete else ("failed" if any_failed else "incomplete")
        workers.append(_worker(
            axis, "agent", agent_id, ref, worker_trace_sha, output_sha, input_match, status
        ))
    selected_ids = task_ids | read_ids
    joint_sha = _copilot_trace_sha(entries, selected_ids, outputs_in_order)
    matched_count = sum(1 for worker in workers if worker["input_match"] is True)
    return _report("copilot", "composed", parent_id, pin, workers, reasons,
                   _base_trace(ref, joint_sha), matched_count, session_format=session_format)


def build_report(args: argparse.Namespace) -> dict:
    host = args.host
    if host not in {"codex", "copilot"}:
        return _report(host if isinstance(host, str) else None, "unknown", None, None, [],
                       ["invalid_host"], _base_trace(args.parent), 0)
    pin, pin_error = _normalize_pin(args.input_sha256)
    if pin_error is not None:
        return _report(host, "unknown", None, pin, [], [pin_error],
                       _base_trace(args.parent), 0)
    if not isinstance(args.parent, str) or not args.parent.strip():
        return _report(host, "unknown", None, pin, [], ["missing_parent_path"],
                       _base_trace(args.parent), 0)
    if args.expected_workers < 1:
        return _report(host, "unknown", None, pin, [], ["invalid_expected_workers"],
                       _base_trace(args.parent), 0)
    if min(args.max_bytes, args.max_lines, args.max_line_bytes) < 1:
        return _report(host, "unknown", None, pin, [], ["invalid_bound"],
                       _base_trace(args.parent), 0)
    if args.axis_map_json is not None:
        axis_map, axis_error = _normalize_axis_map(args.axis_map_json)
        if axis_error is not None:
            return _report(host, "unknown", None, pin, [], [axis_error],
                           _base_trace(args.parent), 0)
        args.axis_map = axis_map
    else:
        args.axis_map = None
    if host == "codex":
        return _parse_codex(args, pin)
    if args.parent_session is not None:
        return _report(host, "unknown", None, pin, [], ["unexpected_parent_session_trace"],
                       _base_trace(args.parent), 0)
    if args.child:
        return _report(host, "unknown", None, pin, [], ["unexpected_child_trace"],
                       _base_trace(args.parent), 0)
    return _parse_copilot(args, pin)


def parser() -> argparse.ArgumentParser:
    instance = argparse.ArgumentParser(description="Observe supplied native execution JSONL traces (read-only, bounded).")
    instance.add_argument("--host")
    instance.add_argument("--parent")
    instance.add_argument("--parent-session", help="optional separate Codex rollout JSONL containing the unique parent session_meta")
    instance.add_argument("--child", action="append", default=[], help="explicit Codex child JSONL path; repeat once per worker")
    instance.add_argument("--input-sha256", dest="input_sha256")
    instance.add_argument(
        "--axis-map-json", dest="axis_map_json",
        help="explicit JSON object mapping native agent path/display name to neutral scenario axis",
    )
    instance.add_argument("--mode", choices=("auto", "direct", "composed"), default="auto")
    instance.add_argument("--expected-workers", type=int, default=2)
    instance.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_BYTES)
    instance.add_argument("--max-lines", type=int, default=DEFAULT_MAX_LINES)
    instance.add_argument("--max-line-bytes", type=int, default=DEFAULT_MAX_LINE_BYTES)
    return instance


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    report = build_report(args)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["status"] in {"verified", "observed"} else 1


if __name__ == "__main__":
    sys.exit(main())
