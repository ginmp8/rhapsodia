#!/usr/bin/env python3
"""Validate the neutral orchestration-evidence/v1 sidecar without claiming runtime proof."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

CONTRACT = "orchestration-evidence/v1"
MAX_BYTES = 2 * 1024 * 1024
SHA256 = re.compile(r"^[0-9a-f]{64}$")
SKILL_ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
PLAN_CONTRACTS = {"dynamic-workflow-plan/v1", "workflow-plan/v1", "workflow-plan/v2"}


class DuplicateJsonKey(ValueError):
    pass


def _pairs_no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise DuplicateJsonKey(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def digest(value: Any) -> str:
    return sha256(canonical_bytes(value))


def task_dedup_key(skill: str, scope: dict[str, Any], input_sha256: str) -> str:
    return digest({"skill": skill, "scope": scope, "input_sha256": input_sha256})


def _is_ref(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 512


def _is_sha(value: Any) -> bool:
    return isinstance(value, str) and SHA256.fullmatch(value) is not None


def _enum(value: Any, choices: set[str]) -> bool:
    return isinstance(value, str) and value in choices


def _error(errors: list[dict[str, str]], code: str, path: str, message: str) -> None:
    errors.append({"code": code, "path": path, "message": message})


def _reason(reasons: list[dict[str, str]], code: str, path: str, message: str, *, blocking: bool) -> None:
    reasons.append({"code": code, "path": path, "message": message, "blocking": blocking})


def _shape(value: Any, required: set[str], allowed: set[str], path: str,
           errors: list[dict[str, str]]) -> bool:
    if not isinstance(value, dict):
        _error(errors, "OBJECT_REQUIRED", path, "value must be an object")
        return False
    for key in sorted(required - value.keys()):
        _error(errors, "FIELD_MISSING", f"{path}.{key}", "required field is missing")
    for key in sorted(value.keys() - allowed):
        _error(errors, "FIELD_UNKNOWN", f"{path}.{key}", "field is not defined by orchestration-evidence/v1")
    return not (value.keys() - allowed)


def _validate_host_binding(document: dict[str, Any], errors: list[dict[str, str]]) -> dict[str, Any]:
    binding = document.get("host_binding")
    refs = ("host_id", "adapter_ref", "capability_ref")
    fields = {*refs, "capability_sha256", "binding_sha256"}
    if not _shape(binding, fields, fields, "$.host_binding", errors):
        return {}
    for field in refs:
        if not _is_ref(binding.get(field)):
            _error(errors, "HOST_BINDING_REF", f"$.host_binding.{field}", "non-empty reference required")
    for field in ("capability_sha256", "binding_sha256"):
        if not _is_sha(binding.get(field)):
            _error(errors, "HOST_BINDING_DIGEST", f"$.host_binding.{field}", "lowercase SHA-256 required")
    plan = document.get("workflow_plan")
    if (isinstance(plan, dict) and _is_sha(plan.get("sha256")) and _is_sha(document.get("axis_plan_sha256"))
            and not any(error["path"].startswith("$.host_binding") for error in errors)):
        expected = digest({
            "workflow_plan_sha256": plan["sha256"],
            "axis_plan_sha256": document["axis_plan_sha256"],
            "host_id": binding["host_id"],
            "adapter_ref": binding["adapter_ref"],
            "capability_ref": binding["capability_ref"],
            "capability_sha256": binding["capability_sha256"],
        })
        if binding["binding_sha256"] != expected:
            _error(errors, "HOST_BINDING_MISMATCH", "$.host_binding.binding_sha256",
                   "binding digest must match both plans and the host, adapter and capability pin")
    return binding


def validate_document(document: Any) -> dict[str, Any]:
    errors: list[dict[str, str]] = []
    reasons: list[dict[str, str]] = []
    top_fields = {"contract", "workflow_plan", "domain_ledger", "axis_plan_sha256", "axes",
                  "host_binding", "axis_results", "declared_status"}
    if not _shape(document, top_fields, top_fields, "$", errors):
        return _result(errors, reasons, "invalid")
    if document.get("contract") != CONTRACT:
        _error(errors, "CONTRACT", "$.contract", f"expected {CONTRACT}")

    plan_fields = {"contract", "ref", "sha256"}
    plan = document.get("workflow_plan")
    if _shape(plan, plan_fields, plan_fields, "$.workflow_plan", errors):
        if not _enum(plan.get("contract"), PLAN_CONTRACTS):
            _error(errors, "PLAN_CONTRACT", "$.workflow_plan.contract", "unsupported existing workflow plan contract")
        if not _is_ref(plan.get("ref")):
            _error(errors, "PLAN_REF", "$.workflow_plan.ref", "plan reference must be non-empty")
        if not _is_sha(plan.get("sha256")):
            _error(errors, "PLAN_DIGEST", "$.workflow_plan.sha256", "plan SHA-256 must be lowercase hexadecimal")

    ledger_fields = {"owner_skill", "ref"}
    ledger = document.get("domain_ledger")
    if _shape(ledger, ledger_fields, ledger_fields, "$.domain_ledger", errors):
        if not isinstance(ledger.get("owner_skill"), str) or not SKILL_ID.fullmatch(ledger.get("owner_skill", "")):
            _error(errors, "LEDGER_OWNER", "$.domain_ledger.owner_skill", "ledger owner must be a skill id")
        if not _is_ref(ledger.get("ref")):
            _error(errors, "LEDGER_REF", "$.domain_ledger.ref", "authoritative domain ledger reference is required")

    declared = document.get("declared_status")
    if not _enum(declared, {"planned", "complete", "partial", "blocked"}):
        _error(errors, "DECLARED_STATUS", "$.declared_status", "unsupported declared status")

    axes = document.get("axes")
    if not isinstance(axes, list) or not axes or len(axes) > 128:
        _error(errors, "AXES_SHAPE", "$.axes", "axes must contain between 1 and 128 declarations")
        axes = []
    axis_fields = {"axis_id", "applicability", "applicability_rationale", "applicability_evidence",
                   "mode", "skill", "scope", "input_sha256", "logical_task_id", "dedup_key_sha256",
                   "executor_separation", "fallback_policy"}
    by_axis: dict[str, dict[str, Any]] = {}
    by_dedup: dict[str, tuple[str, str, str, str]] = {}
    by_task: dict[str, str] = {}
    for index, axis in enumerate(axes):
        path = f"$.axes[{index}]"
        required = axis_fields - {"applicability_evidence"}
        if not _shape(axis, required, axis_fields, path, errors):
            continue
        axis_id = axis.get("axis_id")
        if not _is_ref(axis_id):
            _error(errors, "AXIS_ID", path + ".axis_id", "axis_id must be non-empty")
        elif axis_id in by_axis:
            _error(errors, "AXIS_DUPLICATE", path + ".axis_id", "axis_id must be unique")
        else:
            by_axis[axis_id] = axis
        if not _enum(axis.get("applicability"), {"applicable", "not-applicable", "unknown"}):
            _error(errors, "APPLICABILITY", path + ".applicability", "unsupported applicability")
        if not _is_ref(axis.get("applicability_rationale")):
            _error(errors, "RATIONALE", path + ".applicability_rationale", "applicability rationale is required")
        evidence = axis.get("applicability_evidence")
        if axis.get("applicability") == "not-applicable":
            if (not isinstance(evidence, dict) or set(evidence) != {"ref", "sha256"}
                    or not _is_ref(evidence.get("ref")) or not _is_sha(evidence.get("sha256"))):
                _error(errors, "NA_EVIDENCE", path + ".applicability_evidence",
                       "not-applicable requires a reference and SHA-256")
        elif evidence is not None and (not isinstance(evidence, dict) or set(evidence) != {"ref", "sha256"}
                                       or not _is_ref(evidence.get("ref")) or not _is_sha(evidence.get("sha256"))):
            _error(errors, "APPLICABILITY_EVIDENCE", path + ".applicability_evidence",
                   "evidence must contain a reference and SHA-256")
        if axis.get("applicability") == "unknown":
            _reason(reasons, "APPLICABILITY_UNKNOWN", path + ".applicability",
                    "unknown applicability cannot satisfy completion", blocking=True)
        if not _enum(axis.get("mode"), {"REQUIRED", "OPTIONAL"}):
            _error(errors, "MODE", path + ".mode", "mode must be REQUIRED or OPTIONAL before dispatch")
        if not isinstance(axis.get("skill"), str) or not SKILL_ID.fullmatch(axis.get("skill", "")):
            _error(errors, "SKILL", path + ".skill", "skill must be a portable skill id")
        scope = axis.get("scope")
        if not isinstance(scope, dict) or not scope:
            _error(errors, "SCOPE", path + ".scope", "scope must be a non-empty object")
        input_digest = axis.get("input_sha256")
        if not _is_sha(input_digest):
            _error(errors, "INPUT_DIGEST", path + ".input_sha256", "input SHA-256 is required")
        logical_id = axis.get("logical_task_id")
        if not _is_ref(logical_id):
            _error(errors, "LOGICAL_TASK_ID", path + ".logical_task_id", "logical task identity is required")
        elif logical_id in by_task:
            _error(errors, "LOGICAL_TASK_COLLISION", path + ".logical_task_id",
                   "logical task id cannot identify different axes")
        else:
            by_task[logical_id] = axis_id if isinstance(axis_id, str) else path
        if not _enum(axis.get("executor_separation"), {"distinct-native-executor", "same-executor-allowed"}):
            _error(errors, "EXECUTOR_SEPARATION", path + ".executor_separation", "unsupported executor separation policy")
        elif (axis.get("mode") == "REQUIRED" and axis.get("applicability") == "applicable"
              and axis.get("executor_separation") != "distinct-native-executor"):
            _error(errors, "REQUIRED_EXECUTOR_SEPARATION", path + ".executor_separation",
                   "applicable REQUIRED axes must declare distinct-native-executor before dispatch")
        if not _enum(axis.get("fallback_policy"), {"none", "direct-specialist"}):
            _error(errors, "FALLBACK_POLICY", path + ".fallback_policy", "fallback policy must be explicit")
        if axis.get("mode") == "REQUIRED" and axis.get("fallback_policy") != "none":
            _error(errors, "REQUIRED_FALLBACK", path + ".fallback_policy",
                   "REQUIRED axes cannot declare a direct-specialist fallback")
        if _is_sha(input_digest) and isinstance(scope, dict) and scope and isinstance(axis.get("skill"), str):
            expected_key = task_dedup_key(axis["skill"], scope, input_digest)
            supplied_key = axis.get("dedup_key_sha256")
            if supplied_key != expected_key:
                _error(errors, "DEDUP_KEY_MISMATCH", path + ".dedup_key_sha256",
                       "dedup key must hash exactly skill, scope, and input_sha256")
            else:
                tuple_value = (axis["skill"], canonical_bytes(scope).decode("utf-8"), input_digest, logical_id)
                previous = by_dedup.get(supplied_key)
                if previous is not None:
                    _error(errors, "DEDUP_KEY_COLLISION", path + ".dedup_key_sha256",
                           "duplicate logical work must be represented once in the axis plan")
                else:
                    by_dedup[supplied_key] = tuple_value

    axis_plan_digest = document.get("axis_plan_sha256")
    if not _is_sha(axis_plan_digest):
        _error(errors, "AXIS_PLAN_DIGEST", "$.axis_plan_sha256", "axis plan SHA-256 is required")
    elif axes and not any(error["path"].startswith("$.axes") for error in errors):
        if axis_plan_digest != digest(axes):
            _error(errors, "AXIS_PLAN_DIGEST_MISMATCH", "$.axis_plan_sha256",
                   "axis plan digest does not match canonical axis declarations")

    binding = _validate_host_binding(document, errors)
    results = document.get("axis_results")
    if not isinstance(results, list) or len(results) > 128:
        _error(errors, "RESULTS_SHAPE", "$.axis_results", "axis_results must be an array with at most 128 rows")
        results = []
    if declared == "planned" and results:
        _error(errors, "PLANNED_HAS_RESULTS", "$.axis_results", "planned records cannot include execution results")

    result_fields = {"axis_id", "logical_task_id", "status", "attempts", "reason"}
    result_by_axis: dict[str, dict[str, Any]] = {}
    attempt_ids: set[str] = set()
    required_trace_hashes: set[str] = set()
    executor_ids: dict[str, set[str]] = {}
    for result_index, axis_result in enumerate(results):
        path = f"$.axis_results[{result_index}]"
        required = result_fields - {"reason"}
        if not _shape(axis_result, required, result_fields, path, errors):
            continue
        axis_id = axis_result.get("axis_id")
        axis = by_axis.get(axis_id) if isinstance(axis_id, str) else None
        if axis is None:
            _error(errors, "RESULT_AXIS_UNKNOWN", path + ".axis_id", "result must reference a declared axis")
            continue
        if axis_id in result_by_axis:
            _error(errors, "RESULT_AXIS_DUPLICATE", path + ".axis_id", "one aggregate result is allowed per axis")
        else:
            result_by_axis[axis_id] = axis_result
        if axis.get("applicability") == "not-applicable":
            _error(errors, "NA_HAS_RESULT", path, "not-applicable axes must not be dispatched")
        if axis_result.get("logical_task_id") != axis.get("logical_task_id"):
            _error(errors, "RESULT_TASK_MISMATCH", path + ".logical_task_id", "result must preserve logical task identity")
        status = axis_result.get("status")
        if not _enum(status, {"complete", "partial", "failed", "blocked", "not-run"}):
            _error(errors, "RESULT_STATUS", path + ".status", "unsupported axis result status")
        if not isinstance(axis_result.get("attempts"), list):
            _error(errors, "ATTEMPTS_SHAPE", path + ".attempts", "attempts must be an array")
            continue
        attempts = axis_result["attempts"]
        if status == "not-run" and attempts:
            _error(errors, "NOT_RUN_HAS_ATTEMPT", path + ".attempts", "not-run result cannot include attempts")
        if not attempts and not _is_ref(axis_result.get("reason")):
            _error(errors, "RESULT_REASON", path + ".reason", "an axis without attempts requires a reason")
        for attempt_index, attempt in enumerate(attempts):
            attempt_path = f"{path}.attempts[{attempt_index}]"
            attempt_fields = {"attempt_id", "attempt_number", "logical_task_id", "dedup_key_sha256",
                              "host_id", "binding_sha256",
                              "route", "native_executor_identity", "adapter_ref", "adapter_status",
                              "trace_evidence", "output_status", "output_sha256"}
            if not _shape(attempt, attempt_fields, attempt_fields, attempt_path, errors):
                continue
            attempt_id = attempt.get("attempt_id")
            if not _is_ref(attempt_id):
                _error(errors, "ATTEMPT_ID", attempt_path + ".attempt_id", "attempt identity is required")
            elif attempt_id in attempt_ids:
                _error(errors, "ATTEMPT_ID_COLLISION", attempt_path + ".attempt_id", "attempt identities must be unique")
            else:
                attempt_ids.add(attempt_id)
            if attempt_id == axis.get("dedup_key_sha256"):
                _error(errors, "ATTEMPT_DEDUP_COLLISION", attempt_path + ".attempt_id",
                       "attempt identity must differ from the logical task dedup key")
            number = attempt.get("attempt_number")
            if isinstance(number, bool) or not isinstance(number, int) or number != attempt_index + 1:
                _error(errors, "ATTEMPT_NUMBER", attempt_path + ".attempt_number",
                       "attempt numbers must be sequential from one for each axis")
            if attempt.get("logical_task_id") != axis.get("logical_task_id"):
                _error(errors, "ATTEMPT_TASK_MISMATCH", attempt_path + ".logical_task_id",
                       "retry must retain the logical task identity")
            if attempt.get("dedup_key_sha256") != axis.get("dedup_key_sha256"):
                _error(errors, "ATTEMPT_DEDUP_MISMATCH", attempt_path + ".dedup_key_sha256",
                       "retry must retain the skill/scope/input dedup key")
            route = attempt.get("route")
            if not _enum(route, {"native-worker", "direct-specialist"}):
                _error(errors, "ATTEMPT_ROUTE", attempt_path + ".route", "unsupported execution route")
                continue
            executor_id = attempt.get("native_executor_identity")
            adapter_ref = attempt.get("adapter_ref")
            adapter_status = attempt.get("adapter_status")
            for field in ("host_id", "binding_sha256"):
                if attempt.get(field) != binding.get(field):
                    _error(errors, "ATTEMPT_BINDING_MISMATCH", f"{attempt_path}.{field}",
                           "attempt must cite the pre-dispatch host binding")
            if route == "native-worker":
                if not _is_ref(executor_id):
                    _reason(reasons, "EXECUTOR_IDENTITY_MISSING", attempt_path + ".native_executor_identity",
                            "native worker identity is unavailable", blocking=True)
                elif axis.get("applicability") == "applicable":
                    executor_ids.setdefault(axis_id, set()).add(executor_id)
                if adapter_ref != binding.get("adapter_ref"):
                    _error(errors, "ATTEMPT_BINDING_MISMATCH", attempt_path + ".adapter_ref",
                           "native attempt must use the pinned adapter")
                if not _enum(adapter_status, {"recognized", "unknown", "unavailable"}):
                    _error(errors, "ADAPTER_STATUS", attempt_path + ".adapter_status",
                           "native route requires recognized, unknown, or unavailable adapter status")
                elif adapter_status != "recognized":
                    _reason(reasons, "ADAPTER_UNRESOLVED", attempt_path + ".adapter_status",
                            "native adapter is unknown or unavailable", blocking=True)
            else:
                if executor_id is not None or adapter_ref is not None or adapter_status != "not-applicable":
                    _error(errors, "DIRECT_EXECUTOR_SHAPE", attempt_path,
                           "direct-specialist route must not claim native executor or adapter identity")
                if axis.get("mode") == "REQUIRED":
                    _reason(reasons, "REQUIRED_DIRECT_ROUTE", attempt_path + ".route",
                            "REQUIRED coverage cannot downgrade to direct-specialist", blocking=True)
                elif axis.get("fallback_policy") != "direct-specialist":
                    _reason(reasons, "FALLBACK_NOT_ALLOWED", attempt_path + ".route",
                            "direct-specialist fallback was not explicitly authorized by the axis plan", blocking=True)
            trace = attempt.get("trace_evidence")
            trace_path = attempt_path + ".trace_evidence"
            if trace is not None:
                observed = {
                    "host_id": binding.get("host_id"),
                    "binding_sha256": binding.get("binding_sha256"),
                    "attempt_id": attempt_id,
                    "input_sha256": axis.get("input_sha256"),
                    "native_executor_identity": executor_id,
                    "output_sha256": attempt.get("output_sha256"),
                }
                if (not isinstance(trace, dict) or set(trace) != {*observed, "ref", "sha256"}
                        or not _is_ref(trace.get("ref")) or not _is_sha(trace.get("sha256"))):
                    _error(errors, "TRACE_SHAPE", trace_path, "expected observed trace reference, SHA-256 and bindings")
                else:
                    for field, expected in observed.items():
                        if trace[field] != expected:
                            _error(errors, "TRACE_BINDING_MISMATCH", f"{trace_path}.{field}",
                                   "trace must match the host binding, axis input and attempt")
                    if axis.get("mode") == "REQUIRED":
                        if trace["sha256"] in required_trace_hashes:
                            _error(errors, "TRACE_DIGEST_COLLISION", trace_path + ".sha256",
                                   "each REQUIRED attempt needs a distinct observed trace digest")
                        required_trace_hashes.add(trace["sha256"])
            output_status = attempt.get("output_status")
            if not _enum(output_status, {"complete", "partial", "failed", "blocked"}):
                _error(errors, "OUTPUT_STATUS", attempt_path + ".output_status", "unsupported output status")
            output_digest = attempt.get("output_sha256")
            if output_digest is not None and not _is_sha(output_digest):
                _error(errors, "OUTPUT_DIGEST", attempt_path + ".output_sha256", "output digest must be lowercase SHA-256")
            if output_status == "complete" and not _is_sha(output_digest):
                _reason(reasons, "OUTPUT_EVIDENCE_MISSING", attempt_path + ".output_sha256",
                        "complete output needs an evidence digest", blocking=False)
            if trace is None and (output_status == "complete" or axis.get("mode") == "REQUIRED"):
                _reason(reasons, "TRACE_MISSING", trace_path,
                        "complete outputs and REQUIRED attempts need observable trace evidence", blocking=False)
        if status == "complete":
            if not attempts:
                _reason(reasons, "COMPLETE_WITHOUT_ATTEMPT", path, "complete result has no attempts", blocking=True)
            elif attempts[-1].get("output_status") != "complete":
                _reason(reasons, "RESULT_NOT_COMPLETE", path, "latest attempt did not complete", blocking=True)
        elif axis.get("mode") == "OPTIONAL" and status == "partial":
            _reason(reasons, "AXIS_PARTIAL", path + ".status",
                    "an applicable axis is partial", blocking=False)
        elif axis.get("mode") == "OPTIONAL" and status in {"failed", "blocked"}:
            _reason(reasons, "AXIS_BLOCKED", path + ".status",
                    "an applicable axis failed or was blocked", blocking=True)

    required_axes = {
        axis_id for axis_id, axis in by_axis.items()
        if axis.get("applicability") == "applicable" and axis.get("mode") == "REQUIRED"
    } if declared != "planned" else set()
    for axis_id in sorted(required_axes):
        if axis_id not in result_by_axis:
            _reason(reasons, "REQUIRED_RESULT_MISSING", "$.axis_results",
                    f"required axis {axis_id} has no result", blocking=True)
            continue
        result = result_by_axis[axis_id]
        if result.get("status") != "complete":
            _reason(reasons, "REQUIRED_AXIS_INCOMPLETE", f"$.axis_results.{axis_id}.status",
                    f"required axis {axis_id} is not complete", blocking=True)
        elif not result.get("attempts"):
            _reason(reasons, "REQUIRED_ATTEMPT_MISSING", f"$.axis_results.{axis_id}.attempts",
                    f"required axis {axis_id} has no attempt", blocking=True)
        else:
            last = result["attempts"][-1]
            if (last.get("route") != "native-worker"
                    or last.get("adapter_status") != "recognized"
                    or not _is_ref(last.get("native_executor_identity"))):
                _reason(reasons, "REQUIRED_NATIVE_EVIDENCE_MISSING", f"$.axis_results.{axis_id}",
                        f"required axis {axis_id} lacks a native executor or recognized adapter",
                        blocking=True)

    if declared != "planned":
        for axis_id, axis in by_axis.items():
            if (axis.get("applicability") != "applicable" or axis_id in result_by_axis
                    or axis.get("mode") != "OPTIONAL"):
                continue
            _reason(reasons, "APPLICABLE_RESULT_MISSING", "$.axis_results",
                    f"applicable axis {axis_id} has no result row; record not-run explicitly if skipped",
                    blocking=False)

    checked_pairs: set[tuple[str, str]] = set()
    for axis_id, axis in by_axis.items():
        if (axis.get("applicability") != "applicable"
                or axis.get("executor_separation") != "distinct-native-executor"):
            continue
        for other_id, other_ids in executor_ids.items():
            if other_id == axis_id or not (executor_ids.get(axis_id, set()) & other_ids):
                continue
            pair = tuple(sorted((axis_id, other_id)))
            if pair in checked_pairs:
                continue
            checked_pairs.add(pair)
            if axis_id in required_axes and other_id in required_axes:
                _error(errors, "EXECUTOR_IDENTITY_COLLISION", f"$.axis_results.{axis_id}",
                       "applicable REQUIRED axes cannot share a native executor, including on retries")
                continue
            _reason(reasons, "EXECUTOR_IDENTITY_COLLISION", f"$.axis_results.{axis_id}",
                    "an axis requiring a distinct native executor shares one with another applicable axis",
                    blocking=True)

    if errors:
        outcome = "invalid"
    elif declared == "planned":
        outcome = "planned"
    elif declared == "blocked":
        outcome = "blocked"
    elif declared == "partial":
        outcome = "partial"
    elif reasons:
        outcome = "blocked" if any(reason["blocking"] for reason in reasons) else "partial"
    elif declared == "complete" and required_axes:
        outcome = "complete-eligible"
    elif declared == "complete":
        _reason(reasons, "NO_REQUIRED_COVERAGE", "$.axes",
                "complete-eligible requires at least one applicable REQUIRED axis", blocking=True)
        outcome = "blocked"
    else:
        outcome = "invalid"
    return _result(errors, reasons, outcome)


def _result(errors: list[dict[str, str]], reasons: list[dict[str, str]], outcome: str) -> dict[str, Any]:
    return {
        "schema": "orchestration-evidence-validation/v1",
        "validation_status": "fail" if errors else "pass",
        "structural_outcome": outcome,
        "complete_eligible": outcome == "complete-eligible" and not errors,
        "host_execution_verified": False,
        "errors": errors,
        "reasons": reasons,
        "notice": "Structural validation cannot authenticate host sessions, traces, evidence truth, or domain correctness."
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate orchestration-evidence/v1 structure and digest relationships.")
    parser.add_argument("evidence", type=Path)
    args = parser.parse_args(argv)
    path = args.evidence
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_BYTES:
        print(json.dumps(_result([{"code": "INPUT_FILE", "path": "$", "message": "input must be a bounded regular file"}],
                                 [], "invalid"), sort_keys=True))
        return 1
    try:
        document = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_pairs_no_duplicates,
                              parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
    except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJsonKey, ValueError):
        print(json.dumps(_result([{"code": "INVALID_JSON", "path": "$", "message": "input is not strict JSON"}],
                                 [], "invalid"), sort_keys=True))
        return 1
    result = validate_document(document)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))
    if result["validation_status"] == "fail":
        return 1
    return 0 if result["structural_outcome"] == "complete-eligible" else 2


if __name__ == "__main__":
    raise SystemExit(main())
