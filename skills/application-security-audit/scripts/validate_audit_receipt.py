#!/usr/bin/env python3
"""Validate an application-security audit receipt without executing workers."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

SCHEMA = "application-security-audit-receipt/v1"
HEX64 = re.compile(r"^[0-9a-f]{64}$")
HEX_COMMIT = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:@+-]{0,255}$")
MAX_RECEIPT_BYTES = 2 * 1024 * 1024
OWNERS_PATH = Path(__file__).resolve().parents[1] / "contracts" / "scenario-owners.json"


class DuplicateJsonKey(ValueError):
    pass


def _pairs_no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise DuplicateJsonKey(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON number is not allowed: {value}")


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def digest(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def load_owner_map(path: Path = OWNERS_PATH) -> dict[str, str]:
    if path.is_symlink() or not path.is_file():
        raise ValueError("scenario owner registry must be a regular file")
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_pairs_no_duplicates,
                      parse_constant=_reject_constant)
    if not isinstance(data, dict) or data.get("schema") != "application-security-scenario-owners/v1":
        raise ValueError("unsupported scenario owner registry")
    rows = data.get("scenarios")
    if not isinstance(rows, list) or len(rows) != 9:
        raise ValueError("scenario owner registry must define exactly nine scenarios")
    owners: dict[str, str] = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not isinstance(row.get("owner_skill"), str):
            raise ValueError("scenario owner registry contains an invalid row")
        if row["id"] in owners:
            raise ValueError(f"duplicate scenario owner id: {row['id']}")
        owners[row["id"]] = row["owner_skill"]
    return owners


def _error(errors: list[dict[str, str]], code: str, path: str, message: str) -> None:
    errors.append({"code": code, "path": path, "message": message})


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _sha(value: Any) -> bool:
    return isinstance(value, str) and HEX64.fullmatch(value) is not None


def _string_list(value: Any, *, hashes: bool = False) -> bool:
    if not isinstance(value, list):
        return False
    if any(not isinstance(item, str) or not item for item in value):
        return False
    if hashes and any(not _sha(item) for item in value):
        return False
    return len(set(value)) == len(value)


def _evidence_refs(value: Any, errors: list[dict[str, str]], path: str, *, required: bool) -> bool:
    if not isinstance(value, list):
        _error(errors, "EVIDENCE_SHAPE", path, "evidence_refs must be an array")
        return False
    if required and not value:
        _error(errors, "NA_EVIDENCE_MISSING", path, "not-applicable requires at least one hashed evidence reference")
        return False
    valid = True
    seen: set[str] = set()
    for index, item in enumerate(value):
        item_path = f"{path}[{index}]"
        if not isinstance(item, dict) or not _nonempty(item.get("ref")) or not _sha(item.get("sha256")):
            _error(errors, "EVIDENCE_SHAPE", item_path, "evidence reference requires a non-empty ref and lowercase SHA-256")
            valid = False
            continue
        if item["ref"] in seen:
            _error(errors, "EVIDENCE_DUPLICATE", item_path, "evidence refs must be unique within this record")
            valid = False
        seen.add(item["ref"])
    return valid


def _identity_valid(identity: Any) -> bool:
    if not isinstance(identity, dict) or identity.get("kind") not in {"git", "artifact"}:
        return False
    if not _nonempty(identity.get("revision")) or not _sha(identity.get("content_sha256")):
        return False
    return identity["kind"] != "git" or (isinstance(identity["revision"], str) and HEX_COMMIT.fullmatch(identity["revision"]) is not None)


def _context_valid(context: Any) -> bool:
    return (
        isinstance(context, dict)
        and context.get("isolation") == "fresh-context"
        and isinstance(context.get("budget_bytes"), int)
        and not isinstance(context.get("budget_bytes"), bool)
        and 1 <= context["budget_bytes"] <= 65536
        and _nonempty(context.get("ref"))
        and _sha(context.get("sha256"))
    )


def _check_record(record: Any, path: str, source_identity: dict[str, Any], errors: list[dict[str, str]]) -> bool:
    """Check digest, trace, identity and result shape for one worker receipt."""
    if not isinstance(record, dict):
        _error(errors, "RECEIPT_SHAPE", path, "worker receipt must be an object")
        return False
    valid = True
    if record.get("source_identity") != source_identity:
        _error(errors, "SOURCE_IDENTITY_MISMATCH", path + ".source_identity", "receipt does not match the pinned audit source")
        valid = False
    if not _context_valid(record.get("context_receipt")):
        _error(errors, "FRESH_CONTEXT_MISSING", path + ".context_receipt", "receipt requires a fresh-context record with a finite byte budget and digest")
        valid = False
    if record.get("status") not in {"complete", "partial", "failed", "blocked"}:
        _error(errors, "RECEIPT_STATUS", path + ".status", "unsupported worker status")
        valid = False
    result = record.get("result")
    if not isinstance(result, dict):
        _error(errors, "RESULT_SHAPE", path + ".result", "result must be an object")
        valid = False
    elif record.get("result_sha256") != digest(result):
        _error(errors, "RESULT_DIGEST_MISMATCH", path + ".result_sha256", "result digest does not match canonical result bytes")
        valid = False
    elif not isinstance(result.get("finding_refs"), list) or any(not _nonempty(ref) or not REF.fullmatch(ref) for ref in result["finding_refs"]):
        _error(errors, "FINDING_REF_SHAPE", path + ".result.finding_refs", "finding_refs must contain bounded non-empty reference IDs")
        valid = False
    elif len(set(result["finding_refs"])) != len(result["finding_refs"]):
        _error(errors, "FINDING_REF_DUPLICATE", path + ".result.finding_refs", "finding_refs must be unique within one result")
        valid = False
    elif record.get("status") == "complete":
        if not isinstance(result.get("reviewed_surfaces"), list) or not result["reviewed_surfaces"]:
            _error(errors, "COVERAGE_MISSING", path + ".result.reviewed_surfaces", "complete result must name reviewed surfaces")
            valid = False
        if not _evidence_refs(result.get("evidence_refs"), errors, path + ".result.evidence_refs", required=True):
            valid = False
    trace = record.get("host_trace")
    if not isinstance(trace, dict) or not _nonempty(trace.get("ref")) or not _sha(trace.get("sha256")):
        _error(errors, "HOST_TRACE_MISSING", path + ".host_trace", "actual host trace reference and SHA-256 are required")
        valid = False
    expected_receipt_digest = digest({key: value for key, value in record.items() if key != "receipt_sha256"})
    if record.get("receipt_sha256") != expected_receipt_digest:
        _error(errors, "RECEIPT_DIGEST_MISMATCH", path + ".receipt_sha256", "receipt digest does not match canonical receipt fields")
        valid = False
    return valid


def validate_receipt(document: Any, owners: dict[str, str] | None = None) -> dict[str, Any]:
    owners = owners if owners is not None else load_owner_map()
    errors: list[dict[str, str]] = []
    reasons: list[str] = []
    if not isinstance(document, dict):
        return {"validation_status": "fail", "structural_outcome": "blocked", "errors": [
            {"code": "DOCUMENT_SHAPE", "path": "$", "message": "receipt must be a JSON object"}], "reasons": []}

    if document.get("schema") != SCHEMA:
        _error(errors, "SCHEMA", "schema", f"expected {SCHEMA}")
    if not _nonempty(document.get("audit_id")):
        _error(errors, "AUDIT_ID", "audit_id", "audit_id is required")
    if document.get("mode") not in {"multi-surface", "full-audit"}:
        _error(errors, "MODE", "mode", "receipt mode must be multi-surface or full-audit")
    execution_mode = document.get("execution_mode")
    if execution_mode not in {"host-workers", "plan-only", "checklist-only"}:
        _error(errors, "EXECUTION_MODE", "execution_mode", "unsupported execution mode")
    claimed_status = document.get("claimed_status")
    if claimed_status not in {"complete", "partial", "blocked"}:
        _error(errors, "CLAIMED_STATUS", "claimed_status", "unsupported claimed status")

    source_identity = document.get("source_identity")
    if not _identity_valid(source_identity):
        _error(errors, "SOURCE_IDENTITY", "source_identity", "pin a Git revision or artifact identity and content SHA-256")
        source_identity = {}

    workflow_plan = document.get("workflow_plan")
    plan_budget_valid = False
    if not isinstance(workflow_plan, dict) or workflow_plan.get("contract") != "dynamic-workflow-plan/v1":
        _error(errors, "WORKFLOW_PLAN", "workflow_plan", "receipt must identify an existing dynamic-workflow-plan/v1")
    else:
        budgets = workflow_plan.get("budgets")
        if (not _nonempty(workflow_plan.get("ref")) or not _sha(workflow_plan.get("sha256"))
                or not isinstance(budgets, dict)):
            _error(errors, "WORKFLOW_PLAN", "workflow_plan", "plan ref, SHA-256, and bounded runtime budgets are required")
        else:
            values = [budgets.get(key) for key in ("max_workers", "max_parallel", "max_total_agents", "max_rounds", "max_retries_per_unit")]
            valid_ints = all(isinstance(value, int) and not isinstance(value, bool) for value in values)
            if (not valid_ints or budgets["max_workers"] < 1 or budgets["max_parallel"] < 1
                    or budgets["max_total_agents"] < 1 or budgets["max_rounds"] != 1
                    or budgets["max_retries_per_unit"] != 0
                    or budgets["max_parallel"] > budgets["max_workers"]
                    or budgets["max_workers"] > budgets["max_total_agents"]
                    or budgets["max_workers"] > 10 or budgets["max_total_agents"] > 11):
                _error(errors, "WORKFLOW_BUDGET", "workflow_plan.budgets", "plan needs finite ceilings, max_parallel <= max_workers <= max_total_agents, one round, and zero retries")
            else:
                plan_budget_valid = True

    plan = document.get("scenario_plan")
    planned: dict[str, dict[str, Any]] = {}
    if not isinstance(plan, list):
        _error(errors, "SCENARIO_COVERAGE", "scenario_plan", "scenario_plan must be an array")
    else:
        for index, row in enumerate(plan):
            path = f"scenario_plan[{index}]"
            if not isinstance(row, dict) or not _nonempty(row.get("scenario_id")):
                _error(errors, "SCENARIO_SHAPE", path, "scenario row requires scenario_id")
                continue
            scenario_id = row["scenario_id"]
            if scenario_id in planned:
                _error(errors, "SCENARIO_DUPLICATE", path, f"duplicate scenario {scenario_id}")
                continue
            planned[scenario_id] = row
            if scenario_id not in owners:
                _error(errors, "SCENARIO_UNKNOWN", path, f"unknown scenario {scenario_id}")
                continue
            if row.get("owner_skill") != owners[scenario_id]:
                _error(errors, "OWNER_MISMATCH", path + ".owner_skill", f"{scenario_id} must be owned by {owners[scenario_id]}")
            if row.get("applicability") not in {"applicable", "not-applicable", "unknown"}:
                _error(errors, "APPLICABILITY", path + ".applicability", "use applicable, not-applicable, or unknown")
            if not _nonempty(row.get("rationale")):
                _error(errors, "RATIONALE_MISSING", path + ".rationale", "record a brief evidence-based rationale")
            refs = row.get("evidence_refs", [])
            if not _evidence_refs(refs, errors, path + ".evidence_refs", required=row.get("applicability") == "not-applicable"):
                pass
            if row.get("applicability") == "unknown":
                reasons.append(f"{scenario_id} applicability is unknown")
        if set(planned) != set(owners):
            _error(errors, "SCENARIO_COVERAGE", "scenario_plan", "scenario plan must contain each of the nine registered IDs exactly once")

    applicable = {scenario_id for scenario_id, row in planned.items() if row.get("applicability") == "applicable"}
    if plan_budget_valid:
        budgets = workflow_plan["budgets"]
        if budgets["max_workers"] < len(applicable) + 1:
            _error(errors, "WORKFLOW_BUDGET", "workflow_plan.budgets.max_workers", "plan must budget one distinct worker per applicable scenario plus the independent reviewer")
    work_receipts = document.get("worker_receipts")
    worker_rows: dict[str, dict[str, Any]] = {}
    worker_finding_refs: list[str] = []
    worker_receipt_digests: list[str] = []
    worker_trace_refs: list[str] = []
    worker_ids: set[str] = set()
    session_ids: set[str] = set()
    context_refs: set[str] = set()
    if not isinstance(work_receipts, list):
        _error(errors, "WORKER_RECEIPTS", "worker_receipts", "worker_receipts must be an array")
        work_receipts = []
    if execution_mode in {"plan-only", "checklist-only"} and work_receipts:
        _error(errors, "FALSE_WORKER_EXECUTION", "worker_receipts", "plan-only/checklist-only cannot contain specialist worker receipts")
    for index, row in enumerate(work_receipts):
        path = f"worker_receipts[{index}]"
        if not isinstance(row, dict):
            _error(errors, "RECEIPT_SHAPE", path, "worker receipt must be an object")
            continue
        scenario_id = row.get("scenario_id")
        if not isinstance(scenario_id, str):
            _error(errors, "WORKER_SCENARIO", path + ".scenario_id", "scenario_id must be a registered string")
            continue
        if scenario_id not in applicable:
            _error(errors, "WORKER_SCENARIO", path + ".scenario_id", "worker receipt must match an applicable scenario")
        elif scenario_id in worker_rows:
            _error(errors, "DUPLICATE_SCENARIO_WORK", path + ".scenario_id", "each applicable scenario has exactly one owner worker")
        else:
            worker_rows[scenario_id] = row
        if scenario_id in owners and row.get("owner_skill") != owners[scenario_id]:
            _error(errors, "OWNER_MISMATCH", path + ".owner_skill", f"{scenario_id} must be assigned to {owners[scenario_id]}")
        worker_id, session_id = row.get("worker_id"), row.get("session_id")
        if not _nonempty(worker_id) or not _nonempty(session_id):
            _error(errors, "WORKER_IDENTITY", path, "worker_id and session_id are required")
        else:
            if worker_id in worker_ids or session_id in session_ids:
                _error(errors, "DUPLICATE_WORKER_SESSION", path, "each domain needs a distinct worker and session")
            worker_ids.add(worker_id)
            session_ids.add(session_id)
        _check_record(row, path, source_identity, errors)
        context = row.get("context_receipt")
        if isinstance(context, dict) and isinstance(context.get("ref"), str):
            if context["ref"] in context_refs:
                _error(errors, "DUPLICATE_CONTEXT", path + ".context_receipt.ref", "each worker needs a distinct fresh-context receipt")
            context_refs.add(context["ref"])
        if isinstance(row.get("receipt_sha256"), str):
            worker_receipt_digests.append(row["receipt_sha256"])
        trace = row.get("host_trace")
        if isinstance(trace, dict) and isinstance(trace.get("ref"), str):
            worker_trace_refs.append(trace["ref"])
        result = row.get("result")
        if isinstance(result, dict) and isinstance(result.get("finding_refs"), list):
            worker_finding_refs.extend(f"{scenario_id}/{item}" for item in result["finding_refs"] if isinstance(item, str))
    if len(set(worker_trace_refs)) != len(worker_trace_refs):
        _error(errors, "DUPLICATE_HOST_TRACE", "worker_receipts", "host trace references must be unique")
    missing_workers = applicable - set(worker_rows)
    if missing_workers:
        reasons.append("missing worker receipt(s): " + ", ".join(sorted(missing_workers)))
    if execution_mode != "host-workers":
        reasons.append(f"execution mode is {execution_mode or 'unknown'}")
    if not work_receipts:
        reasons.append("no actual specialist worker receipts are present")
    for scenario_id, row in worker_rows.items():
        if row.get("status") != "complete":
            reasons.append(f"{scenario_id} worker status is {row.get('status', 'unknown')}")

    review = document.get("independent_review")
    review_finding_refs: list[str] = []
    review_complete = False
    if not isinstance(review, dict):
        reasons.append("independent cross-domain review is missing")
    else:
        if review.get("role") != "independent-cross-domain-verifier" or review.get("owner_skill") != "bug-security-hunter":
            _error(errors, "REVIEWER_OWNER", "independent_review", "reviewer must be bug-security-hunter in the cross-domain verifier role")
        reviewer_id, reviewer_session = review.get("worker_id"), review.get("session_id")
        if not _nonempty(reviewer_id) or not _nonempty(reviewer_session):
            _error(errors, "REVIEWER_IDENTITY", "independent_review", "independent reviewer worker_id and session_id are required")
        elif reviewer_id in worker_ids or reviewer_session in session_ids:
            _error(errors, "REVIEWER_NOT_INDEPENDENT", "independent_review", "reviewer must use a distinct worker and session")
        if review.get("source_identity") != source_identity:
            _error(errors, "SOURCE_IDENTITY_MISMATCH", "independent_review.source_identity", "reviewer does not match the pinned audit source")
        expected_scenarios = sorted(worker_rows)
        covered = review.get("covered_scenario_ids")
        if not _string_list(covered) or sorted(covered) != expected_scenarios:
            _error(errors, "REVIEW_COVERAGE", "independent_review.covered_scenario_ids", "reviewer must cover every worker result exactly once")
        reviewed_digests = review.get("reviewed_worker_receipt_sha256")
        if not _string_list(reviewed_digests, hashes=True) or sorted(reviewed_digests) != sorted(worker_receipt_digests):
            _error(errors, "REVIEW_RECEIPTS", "independent_review.reviewed_worker_receipt_sha256", "reviewer must identify every worker receipt digest")
        reviewed_traces = review.get("reviewed_host_trace_refs")
        if not _string_list(reviewed_traces) or sorted(reviewed_traces) != sorted(worker_trace_refs):
            _error(errors, "REVIEW_TRACES", "independent_review.reviewed_host_trace_refs", "reviewer must identify every worker host trace reference")
        _check_record(review, "independent_review", source_identity, errors)
        review_context = review.get("context_receipt")
        if isinstance(review_context, dict) and isinstance(review_context.get("ref"), str):
            if review_context["ref"] in context_refs:
                _error(errors, "DUPLICATE_CONTEXT", "independent_review.context_receipt.ref", "reviewer needs a distinct fresh-context receipt")
            context_refs.add(review_context["ref"])
        result = review.get("result")
        if isinstance(result, dict) and isinstance(result.get("finding_refs"), list):
            review_finding_refs.extend(f"independent-review/{item}" for item in result["finding_refs"] if isinstance(item, str))
        review_trace = review.get("host_trace")
        if isinstance(review_trace, dict) and review_trace.get("ref") in worker_trace_refs:
            _error(errors, "DUPLICATE_HOST_TRACE", "independent_review.host_trace", "reviewer must have a distinct host trace")
        review_complete = review.get("status") == "complete"
        if not review_complete:
            reasons.append("independent cross-domain review is not complete")

    expected_finding_refs = worker_finding_refs + review_finding_refs
    synthesis = document.get("synthesis")
    if not isinstance(synthesis, dict):
        reasons.append("coordinator synthesis is missing")
    else:
        groups = synthesis.get("finding_groups")
        if not isinstance(groups, list):
            _error(errors, "SYNTHESIS_SHAPE", "synthesis.finding_groups", "finding_groups must be an array")
        else:
            ids: set[str] = set()
            keys: set[str] = set()
            seen_sources: list[str] = []
            for index, group in enumerate(groups):
                path = f"synthesis.finding_groups[{index}]"
                if not isinstance(group, dict) or not _nonempty(group.get("finding_id")) or not _nonempty(group.get("dedupe_key")):
                    _error(errors, "SYNTHESIS_SHAPE", path, "each group requires finding_id and dedupe_key")
                    continue
                if group["finding_id"] in ids or group["dedupe_key"] in keys:
                    _error(errors, "DUPLICATE_FINDING", path, "finding IDs and dedupe keys must be unique after coordinator synthesis")
                ids.add(group["finding_id"])
                keys.add(group["dedupe_key"])
                if group.get("disposition") not in {"finding", "not-a-finding"}:
                    _error(errors, "SYNTHESIS_DISPOSITION", path + ".disposition", "disposition must be finding or not-a-finding")
                if group.get("disposition") == "not-a-finding" and not _nonempty(group.get("reason")):
                    _error(errors, "SYNTHESIS_REASON", path + ".reason", "not-a-finding disposition requires a reason")
                refs = group.get("source_refs")
                if not isinstance(refs, list) or not refs or any(not _nonempty(ref) for ref in refs):
                    _error(errors, "SYNTHESIS_SOURCES", path + ".source_refs", "each group needs one or more source finding refs")
                    continue
                if len(set(refs)) != len(refs):
                    _error(errors, "DUPLICATE_FINDING_SOURCE", path + ".source_refs", "source refs cannot repeat within a finding group")
                seen_sources.extend(refs)
            if len(set(seen_sources)) != len(seen_sources):
                _error(errors, "DUPLICATE_FINDING_SOURCE", "synthesis.finding_groups", "each worker finding must be assigned to one final group")
            if sorted(seen_sources) != sorted(expected_finding_refs):
                _error(errors, "SYNTHESIS_PARTITION", "synthesis.finding_groups", "groups must account for every worker and reviewer finding exactly once")
        if synthesis.get("status") != "complete":
            reasons.append("coordinator synthesis is not complete")

    complete_ready = (
        execution_mode == "host-workers"
        and bool(applicable)
        and not missing_workers
        and all(row.get("status") == "complete" for row in worker_rows.values())
        and review_complete
        and isinstance(review, dict)
        and isinstance(synthesis, dict)
        and synthesis.get("status") == "complete"
        and not reasons
        and not errors
    )
    if claimed_status == "complete" and not complete_ready:
        _error(errors, "FALSE_COMPLETE", "claimed_status", "complete is not supported by all required scenario, worker, trace-reference, review, and synthesis evidence")

    if not work_receipts or execution_mode in {"plan-only", "checklist-only"}:
        outcome = "blocked"
    elif complete_ready and claimed_status == "complete":
        outcome = "complete-eligible"
    else:
        outcome = "partial"
    return {
        "validation_status": "pass" if not errors else "fail",
        "structural_outcome": outcome,
        "claimed_status": claimed_status,
        "scenario_count": len(owners),
        "applicable_scenarios": len(applicable),
        "not_applicable_scenarios": sum(row.get("applicability") == "not-applicable" for row in planned.values()),
        "unknown_scenarios": sum(row.get("applicability") == "unknown" for row in planned.values()),
        "worker_receipts": len(work_receipts),
        "unique_finding_groups": sum(group.get("disposition") == "finding" for group in synthesis.get("finding_groups", []) if isinstance(group, dict)) if isinstance(synthesis, dict) and isinstance(synthesis.get("finding_groups"), list) else 0,
        "host_trace_authenticity": "not-verified-by-this-structural-validator",
        "reasons": sorted(set(reasons)),
        "errors": errors,
    }


def load_receipt(path: Path) -> Any:
    if path.is_symlink() or not path.is_file():
        raise ValueError("receipt input must be a regular file")
    raw = path.read_bytes()
    if len(raw) > MAX_RECEIPT_BYTES:
        raise ValueError(f"receipt exceeds {MAX_RECEIPT_BYTES} bytes")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs_no_duplicates, parse_constant=_reject_constant)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    try:
        owners = load_owner_map()
        document = load_receipt(args.receipt)
        result = validate_receipt(document, owners)
    except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"validation_status": "fail", "structural_outcome": "blocked",
                          "errors": [{"code": "INPUT", "path": "$", "message": str(exc)}]}, indent=2))
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    if result["validation_status"] == "fail":
        return 1
    return 0 if result["structural_outcome"] == "complete-eligible" else 2


if __name__ == "__main__":
    raise SystemExit(main())
