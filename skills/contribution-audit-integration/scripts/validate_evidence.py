#!/usr/bin/env python3
"""Deterministic stdlib validator for historical integration evidence bundles."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True

INPUT_SCHEMA = "contribution-audit-integration/evidence-bundle-v1"
RECEIPT_SCHEMA = "contribution-audit-integration/evidence-receipt-v1"
SHA_RE = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
SHA256_RE = re.compile(r"[0-9a-f]{64}")
KINDS = {"integration", "topic-head-publication", "synthetic-pr-merge", "current-ancestry"}
COVERAGE = {"complete", "partial", "truncated", "denied", "unavailable", "unknown"}
DELTA = {"empty", "whitespace-candidate", "changed", "unknown"}


class Invalid(ValueError):
    pass


class Conflict(ValueError):
    pass


def instant(value, field):
    if not isinstance(value, str) or len(value) < 16 or value[10] not in "T ":
        raise Invalid(f"{field}: expected an aware ISO-8601 timestamp")
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise Invalid(f"{field}: invalid timestamp") from exc
    if stamp.tzinfo is None:
        raise Invalid(f"{field}: timestamp must include a UTC offset")
    return stamp.astimezone(timezone.utc)


def iso(stamp):
    return stamp.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def full_sha(value, field, allow_none=False):
    if value is None and allow_none:
        return None
    if not isinstance(value, str) or not SHA_RE.fullmatch(value):
        raise Invalid(f"{field}: expected a full lowercase Git SHA")
    return value


def reject_unknown(record, allowed, where):
    if not isinstance(record, dict):
        raise Invalid(f"{where}: must be an object")
    extra = sorted(set(record) - allowed)
    if extra:
        raise Invalid(f"{where}: unsupported fields {extra}")


def parse_contributions(raw, repository):
    items = raw.get("contributions")
    if not isinstance(items, list):
        raise Invalid("contributions: must be a list")
    allowed = {"repository", "sha", "source_time", "parents", "baseline_sha", "delta", "packet_id"}
    by_key = {}
    for index, row in enumerate(items):
        where = f"contributions[{index}]"
        reject_unknown(row, allowed, where)
        repo = row.get("repository", repository)
        if repo != repository:
            raise Invalid(f"{where}: repository does not match bundle repository")
        sha = full_sha(row.get("sha"), f"{where}.sha")
        source_time = instant(row.get("source_time"), f"{where}.source_time")
        parents_raw = row.get("parents")
        if not isinstance(parents_raw, list):
            raise Invalid(f"{where}.parents: must be a list")
        parents = [
            full_sha(parent, f"{where}.parents[{parent_index}]")
            for parent_index, parent in enumerate(parents_raw)
        ]
        baseline = full_sha(row.get("baseline_sha"), f"{where}.baseline_sha")
        delta = row.get("delta", "unknown")
        if delta not in DELTA:
            raise Invalid(f"{where}.delta: unsupported class")
        packet = row.get("packet_id")
        if packet is not None and (not isinstance(packet, str) or not packet.strip()):
            raise Invalid(f"{where}.packet_id: must be a non-empty string")
        norm = {
            "repository": repo,
            "sha": sha,
            "source_time": iso(source_time),
            "parents": parents,
            "baseline_sha": baseline,
            "delta": delta,
            "packet_id": packet,
        }
        key = (repo, sha)
        if key in by_key:
            existing = by_key[key]
            for field in ("repository", "source_time", "parents", "baseline_sha", "delta"):
                if existing[field] != norm[field]:
                    raise Conflict(
                        f"contradictory duplicate contribution {repo}@{sha}: {field} differs"
                    )
            if (
                existing["packet_id"]
                and norm["packet_id"]
                and existing["packet_id"] != norm["packet_id"]
            ):
                raise Conflict(
                    f"contradictory duplicate contribution {repo}@{sha}: packet_id differs"
                )
            if not existing["packet_id"]:
                existing["packet_id"] = norm["packet_id"]
            continue
        norm["_source"] = source_time
        by_key[key] = norm
    return [by_key[key] for key in sorted(by_key)]


def parse_events(raw, repository):
    items = raw.get("events")
    if not isinstance(items, list):
        raise Invalid("events: must be a list")
    allowed = {
        "id",
        "provider",
        "repository",
        "kind",
        "event_time",
        "coverage",
        "merged",
        "base_ref",
        "base_sha",
        "contribution_shas",
        "integrated_sha",
        "synthetic_merge_sha",
    }
    by_id = {}
    for index, row in enumerate(items):
        where = f"events[{index}]"
        reject_unknown(row, allowed, where)
        event_id = row.get("id")
        if not isinstance(event_id, str) or not event_id.strip():
            raise Invalid(f"{where}.id: must be a non-empty string")
        provider = row.get("provider")
        if not isinstance(provider, str) or not provider.strip():
            raise Invalid(f"{where}.provider: must be a non-empty string")
        repo = row.get("repository", repository)
        if repo != repository:
            raise Invalid(f"{where}: repository does not match bundle repository")
        kind = row.get("kind")
        if kind not in KINDS:
            raise Invalid(f"{where}.kind: unsupported event kind")
        event_time = instant(row.get("event_time"), f"{where}.event_time")
        coverage = row.get("coverage")
        if coverage not in COVERAGE:
            raise Invalid(f"{where}.coverage: unsupported coverage")
        merged = row.get("merged")
        if not isinstance(merged, bool):
            raise Invalid(f"{where}.merged: must be boolean")
        base_ref = row.get("base_ref")
        if base_ref is not None and (not isinstance(base_ref, str) or not base_ref.strip()):
            raise Invalid(f"{where}.base_ref: must be a non-empty string or null")
        base_sha = full_sha(row.get("base_sha"), f"{where}.base_sha", allow_none=True)
        shas_raw = row.get("contribution_shas", [])
        if not isinstance(shas_raw, list):
            raise Invalid(f"{where}.contribution_shas: must be a list")
        contribution_shas = [
            full_sha(item, f"{where}.contribution_shas[{sha_index}]")
            for sha_index, item in enumerate(shas_raw)
        ]
        integrated_sha = full_sha(
            row.get("integrated_sha"), f"{where}.integrated_sha", allow_none=True
        )
        synthetic = full_sha(
            row.get("synthetic_merge_sha"), f"{where}.synthetic_merge_sha", allow_none=True
        )
        norm = {
            "id": event_id,
            "provider": provider,
            "repository": repo,
            "kind": kind,
            "event_time": iso(event_time),
            "coverage": coverage,
            "merged": merged,
            "base_ref": base_ref,
            "base_sha": base_sha,
            "contribution_shas": sorted(set(contribution_shas)),
            "integrated_sha": integrated_sha,
            "synthetic_merge_sha": synthetic,
        }
        if event_id in by_id:
            existing = by_id[event_id]
            for field in norm:
                if existing[field] != norm[field]:
                    raise Conflict(f"contradictory duplicate event {event_id}: {field} differs")
            continue
        norm["_event_time"] = event_time
        by_id[event_id] = norm
    return [by_id[event_id] for event_id in sorted(by_id, key=lambda item: (by_id[item]["_event_time"], item))]


def parse_current_state(raw, repository):
    if "current_state" not in raw:
        return None
    state = raw["current_state"]
    reject_unknown(state, {"base_ref", "base_sha", "contains_shas"}, "current_state")
    base_ref = state.get("base_ref")
    if not isinstance(base_ref, str) or not base_ref.strip():
        raise Invalid("current_state.base_ref: must be a non-empty string")
    base_sha = full_sha(state.get("base_sha"), "current_state.base_sha")
    shas = state.get("contains_shas")
    if not isinstance(shas, list):
        raise Invalid("current_state.contains_shas: must be a list")
    contains = [
        full_sha(item, f"current_state.contains_shas[{index}]")
        for index, item in enumerate(shas)
    ]
    return {
        "base_ref": base_ref,
        "base_sha": base_sha,
        "contains_shas": sorted(set(contains)),
        "used_as_integration_evidence": False,
    }


def parse_worker(raw, require_worker):
    if "worker" in raw:
        worker = raw["worker"]
        reject_unknown(
            worker,
            {"worker_id", "invocation_id", "status", "input_sha256"},
            "worker",
        )
        for field in ("worker_id", "invocation_id", "status"):
            value = worker.get(field)
            if not isinstance(value, str) or not value.strip():
                raise Invalid(f"worker.{field}: must be a non-empty string")
        digest = worker.get("input_sha256")
        if digest is not None:
            if not isinstance(digest, str) or not SHA256_RE.fullmatch(digest):
                raise Invalid("worker.input_sha256: expected 64 lowercase hex characters")
            payload = {key: value for key, value in raw.items() if key != "worker"}
            canonical = json.dumps(
                payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True
            ).encode("utf-8")
            if hashlib.sha256(canonical).hexdigest() != digest:
                raise Conflict("worker.input_sha256 does not match the exact bounded input")
        if worker["status"] != "completed":
            return {
                "state": "unknown",
                "reason": "worker-receipt-not-completed",
                "worker_id": worker["worker_id"],
                "invocation_id": worker["invocation_id"],
            }
        if require_worker and digest is None:
            return {
                "state": "unknown",
                "reason": "missing-worker-input-sha256",
                "worker_id": worker["worker_id"],
                "invocation_id": worker["invocation_id"],
            }
        result = {
            "state": "recorded",
            "worker_id": worker["worker_id"],
            "invocation_id": worker["invocation_id"],
        }
        if digest is not None:
            result["input_sha256"] = digest
        return result
    if require_worker:
        return {"state": "unknown", "reason": "missing-worker-receipt"}
    return {"state": "not-required"}


def classify_event(event, cutoff):
    if (
        event["kind"] != "integration"
        or event["merged"] is not True
        or event["synthetic_merge_sha"] is not None
    ):
        if event["kind"] != "integration":
            reason = "non-integration-event-kind"
        elif event["merged"] is not True:
            reason = "provider-merged-false"
        else:
            reason = "synthetic-merge-sha"
        return "not-integration", reason
    if event["coverage"] != "complete":
        return "unknown", "incomplete-provider-evidence"
    if event["_event_time"] > cutoff:
        return "excluded-by-cutoff", "integration-event-after-cutoff"
    missing = []
    if not event["base_ref"]:
        missing.append("base_ref")
    if event["base_sha"] is None:
        missing.append("base_sha")
    if not event["contribution_shas"]:
        missing.append("contribution_shas")
    if event["integrated_sha"] is None:
        missing.append("integrated_sha")
    if missing:
        return "unknown", "missing-pinned-evidence:" + ",".join(missing)
    return "integration-included", None


def validate(raw, require_worker=False):
    if not isinstance(raw, dict):
        raise Invalid("bundle must be a JSON object")
    reject_unknown(
        raw,
        {
            "schema",
            "repository",
            "cutoff",
            "observed_at",
            "contributions",
            "events",
            "current_state",
            "worker",
        },
        "bundle",
    )
    if raw.get("schema") != INPUT_SCHEMA:
        raise Invalid("bundle.schema: expected " + INPUT_SCHEMA)
    repository = raw.get("repository")
    if (
        not isinstance(repository, str)
        or not repository.strip()
        or any(char.isspace() for char in repository)
    ):
        raise Invalid("bundle.repository: expected a non-empty repository identifier")
    cutoff = instant(raw.get("cutoff"), "cutoff")
    observed = instant(raw.get("observed_at"), "observed_at")
    contributions = parse_contributions(raw, repository)
    events = parse_events(raw, repository)
    current_state = parse_current_state(raw, repository)
    worker = parse_worker(raw, require_worker)

    event_rows = []
    for event in events:
        if event["_event_time"] > observed:
            raise Invalid(
                f"event {event['id']}: event_time occurs after observed_at"
            )
        disposition, reason = classify_event(event, cutoff)
        row = {key: value for key, value in event.items() if not key.startswith("_")}
        row["disposition"] = disposition
        row["reason"] = reason
        event_rows.append(row)

    rows_by_sha = {}
    for row in event_rows:
        for sha in row["contribution_shas"]:
            rows_by_sha.setdefault(sha, []).append(row)

    unknown_present = worker["state"] == "unknown"
    contribution_rows = []
    for obj in contributions:
        code_counted = obj["_source"] <= cutoff
        matches = [
            row for row in rows_by_sha.get(obj["sha"], []) if row["repository"] == obj["repository"]
        ]
        included = sorted(row["id"] for row in matches if row["disposition"] == "integration-included")
        excluded = sorted(row["id"] for row in matches if row["disposition"] == "excluded-by-cutoff")
        unknown_events = sorted(row["id"] for row in matches if row["disposition"] == "unknown")
        non_integration = sorted(row["id"] for row in matches if row["disposition"] == "not-integration")
        if included:
            integration_status, integration_count, reason = "integrated", 1, None
        elif excluded:
            integration_status, integration_count = "excluded-by-cutoff", 0
            reason = "known-integration-event-after-cutoff"
        elif unknown_events:
            integration_status, integration_count = "unknown", 0
            reason = "incomplete-or-missing-provider-evidence"
        else:
            integration_status, integration_count = "unknown", 0
            reason = (
                "only-non-integration-evidence"
                if non_integration
                else "no-provider-integration-evidence"
            )
        if integration_status == "unknown":
            unknown_present = True
        contribution_rows.append(
            {
                "packet_id": obj["packet_id"],
                "repository": obj["repository"],
                "sha": obj["sha"],
                "parents": obj["parents"],
                "baseline_sha": obj["baseline_sha"],
                "source_time": obj["source_time"],
                "observed_at": iso(observed),
                "delta": {"class": obj["delta"], "semantic_proof": False},
                "code": {
                    "count": 1 if code_counted else 0,
                    "status": (
                        "counted-at-or-before-cutoff"
                        if code_counted
                        else "source-commit-after-cutoff"
                    ),
                },
                "integration": {
                    "status": integration_status,
                    "count": integration_count,
                    "event_ids": included,
                    "excluded_future_event_ids": excluded,
                    "unknown_event_ids": unknown_events,
                    "non_integration_event_ids": non_integration,
                    "reason": reason,
                },
            }
        )

    if any(row["disposition"] == "unknown" for row in event_rows):
        unknown_present = True

    totals = {
        "unique_code_contributions": len(contribution_rows),
        "code_contributions_counted": sum(row["code"]["count"] for row in contribution_rows),
        "integrated_contributions_counted": sum(
            row["integration"]["count"] for row in contribution_rows
        ),
        "integration_events_included": sum(
            1 for row in event_rows if row["disposition"] == "integration-included"
        ),
        "events_excluded_by_cutoff": sum(
            1 for row in event_rows if row["disposition"] == "excluded-by-cutoff"
        ),
        "events_not_integration": sum(
            1 for row in event_rows if row["disposition"] == "not-integration"
        ),
        "events_unknown": sum(1 for row in event_rows if row["disposition"] == "unknown"),
    }
    receipt = {
        "schema": RECEIPT_SCHEMA,
        "status": "unknown" if unknown_present else "ready",
        "repository": repository,
        "cutoff": iso(cutoff),
        "observed_at": iso(observed),
        "worker_receipt": worker,
        "contributions": contribution_rows,
        "events": event_rows,
        "totals": totals,
    }
    if current_state is not None:
        receipt["current_state"] = current_state
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Validate a bounded historical integration evidence bundle."
    )
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--require-worker", action="store_true")
    args = parser.parse_args(argv)
    try:
        try:
            raw = json.loads(args.input.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise Invalid(f"unable to read JSON bundle: {exc}") from exc
        receipt = validate(raw, args.require_worker)
        exit_code = 0 if receipt["status"] == "ready" else 2
    except Conflict as exc:
        receipt = {"schema": RECEIPT_SCHEMA, "status": "conflicting", "error": str(exc)}
        exit_code = 2
    except Invalid as exc:
        receipt = {"schema": RECEIPT_SCHEMA, "status": "invalid", "error": str(exc)}
        exit_code = 2
    print(json.dumps(receipt, sort_keys=True))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
