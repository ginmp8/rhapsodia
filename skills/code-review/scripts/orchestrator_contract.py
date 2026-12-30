#!/usr/bin/env python3
"""Deterministic helpers for code-review-orchestration/v1.

The module validates plans, host-discovered capability records, and receipts.
It does not discover or invoke host contexts and never manufactures trace evidence.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys

sys.dont_write_bytecode = True

CONTRACT_VERSION = "code-review-orchestration/v1"
AXES = (
    {
        "axis": "standards",
        "specialist": "code-standards-review",
        "required": True,
        "report_section": "Standards",
    },
    {
        "axis": "spec",
        "specialist": "pr-spec-delta-review",
        "required": True,
        "report_section": "Spec",
    },
)
AXIS_BY_ID = {axis["axis"]: axis for axis in AXES}
REQUIRED_SCOPE_KEYS = ("repository", "base", "head", "diff_identity")
OPTIONAL_SCOPE_KEYS = ("spec_sources", "paths")
RESULT_STATUSES = frozenset({"complete", "partial", "blocked", "unverified"})


def canonical_json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_digest(value: object) -> str:
    if isinstance(value, (bytes, bytearray)):
        data = bytes(value)
    elif isinstance(value, str):
        data = value.encode("utf-8")
    else:
        data = canonical_json(value).encode("utf-8")
    return "sha256:" + hashlib.sha256(data).hexdigest()


def build_logical_plan(scope: object) -> dict:
    if not isinstance(scope, dict):
        raise ValueError("scope must be an object")
    missing = [
        key
        for key in REQUIRED_SCOPE_KEYS
        if not isinstance(scope.get(key), str) or not scope[key].strip()
    ]
    if missing:
        raise ValueError("scope missing non-empty fields: " + ", ".join(missing))
    normalized = {key: scope[key].strip() for key in REQUIRED_SCOPE_KEYS}
    for key in OPTIONAL_SCOPE_KEYS:
        if key in scope:
            normalized[key] = scope[key]
    return {
        "contract_version": CONTRACT_VERSION,
        "scope": normalized,
        "input_digest": sha256_digest(normalized),
        "axes": [dict(axis) for axis in AXES],
    }


def evaluate_capability(plan: object, capability: object) -> dict:
    if not isinstance(plan, dict) or plan.get("contract_version") != CONTRACT_VERSION:
        raise ValueError("plan must use " + CONTRACT_VERSION)
    result = {
        "contract_version": CONTRACT_VERSION,
        "input_digest": plan.get("input_digest"),
        "adapter": None,
        "dispatch": "blocked",
        "native_independent_contexts": False,
        "observed": False,
        "reason": "no host-discovered capability record supplied",
        "direct_fallback": {
            "allowed": True,
            "satisfies_required_coverage": False,
        },
        "axes": [
            {
                "axis": axis["axis"],
                "specialist": axis["specialist"],
                "required": axis["required"],
                "dispatch": "blocked",
            }
            for axis in AXES
        ],
    }
    if not isinstance(capability, dict):
        return result

    adapter = capability.get("adapter")
    if isinstance(adapter, str) and adapter.strip():
        result["adapter"] = adapter.strip()
    observed = capability.get("observed") is True
    supported = capability.get("supports_independent_contexts") is True
    result["observed"] = observed
    result["native_independent_contexts"] = observed and supported
    if observed and supported:
        result["dispatch"] = "ready"
        result["reason"] = "observed host-native independent context capability"
        for axis in result["axes"]:
            axis["dispatch"] = "dispatch-required"
    elif not observed:
        result["reason"] = (
            "host-native independent context capability was not observed; "
            "static metadata is insufficient"
        )
    else:
        result["reason"] = "host-native independent context capability is unavailable"
    return result


def classify_receipt(receipt: object) -> str:
    if not isinstance(receipt, dict):
        return "invalid"
    version = receipt.get("receipt_version")
    if version == 1:
        return "v1"
    if version in (None, 0, "0", "v0") and any(
        key in receipt for key in ("skill", "scope", "result")
    ):
        return "legacy"
    return "invalid"


def _nonempty_str(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _context_identity(receipt: dict) -> tuple[str, ...]:
    context = receipt.get("context")
    if not isinstance(context, dict):
        return ()
    ids = []
    for key in ("session_id", "trace_id"):
        value = context.get(key)
        if _nonempty_str(value):
            ids.append(value.strip())
    return tuple(ids)


def validate_receipt(receipt: object, plan: dict, expected_axis: str) -> list[str]:
    errors: list[str] = []
    if not isinstance(plan, dict):
        raise ValueError("plan must be an object")
    axis_spec = AXIS_BY_ID.get(expected_axis)
    if axis_spec is None:
        return ["unknown axis: " + str(expected_axis)]
    if not isinstance(receipt, dict):
        return ["receipt must be an object"]
    if receipt.get("receipt_version") != 1:
        if classify_receipt(receipt) == "legacy":
            return ["legacy receipt is readable but cannot satisfy required coverage"]
        errors.append("receipt_version must be 1")
    if receipt.get("orchestrator_skill") != "code-review":
        errors.append("orchestrator_skill must be code-review")
    if receipt.get("axis") != expected_axis:
        errors.append("axis must be " + expected_axis)
    if receipt.get("specialist_skill") != axis_spec["specialist"]:
        errors.append("specialist_skill must be " + axis_spec["specialist"])
    if receipt.get("scope") != plan.get("scope"):
        errors.append("scope does not match the pinned plan")
    if receipt.get("input_digest") != plan.get("input_digest"):
        errors.append("input_digest does not match the pinned plan")

    context = receipt.get("context")
    if not isinstance(context, dict):
        errors.append("context must be an object")
    else:
        if context.get("kind") != "host-native-independent":
            errors.append("context.kind must be host-native-independent")
        if context.get("observed") is not True:
            errors.append("context.observed must be true; observed trace only")
        if not _nonempty_str(context.get("adapter")):
            errors.append("context.adapter must be non-empty")
        if not _nonempty_str(context.get("session_id")) and not _nonempty_str(
            context.get("trace_id")
        ):
            errors.append("context requires non-empty session_id or trace_id")

    result = receipt.get("result")
    if not isinstance(result, dict):
        errors.append("result must be an object")
    else:
        if result.get("status") not in RESULT_STATUSES:
            errors.append("result.status is invalid")
        if not _nonempty_str(result.get("report")):
            errors.append("result.report must be non-empty")
    return errors


def assemble_report(
    plan: dict,
    capability: object,
    receipts: object = None,
    legacy_inputs: object = None,
) -> dict:
    if not isinstance(plan, dict) or plan.get("contract_version") != CONTRACT_VERSION:
        raise ValueError("plan must use " + CONTRACT_VERSION)
    capability_result = evaluate_capability(plan, capability)
    entries: list[dict] = []
    legacy: list[dict] = list(legacy_inputs) if isinstance(legacy_inputs, list) else []
    valid_receipts: list[tuple[int, dict]] = []
    checks: list[dict] = []
    receipt_list = receipts if isinstance(receipts, list) else []

    for index, receipt in enumerate(receipt_list):
        kind = classify_receipt(receipt)
        if kind == "legacy":
            legacy.append(
                {
                    "index": index,
                    "classification": "legacy_non_independent",
                    "receipt": receipt,
                }
            )
            continue
        axis_id = receipt.get("axis") if isinstance(receipt, dict) else None
        if axis_id not in AXIS_BY_ID:
            entries.append(
                {
                    "index": index,
                    "classification": "invalid",
                    "valid": False,
                    "errors": ["receipt axis must be standards or spec"],
                }
            )
            continue
        errors = validate_receipt(receipt, plan, axis_id)
        if not errors:
            identity = _context_identity(receipt)
            for prior_index, prior in valid_receipts:
                if set(identity) & set(_context_identity(prior)):
                    errors.append(
                        "context identity is not distinct from receipt index "
                        + str(prior_index)
                    )
                    break
        valid = not errors
        entries.append(
            {
                "index": index,
                "classification": kind,
                "axis": axis_id,
                "specialist_skill": (
                    receipt.get("specialist_skill") if isinstance(receipt, dict) else None
                ),
                "valid": valid,
                "errors": errors,
            }
        )
        if valid:
            valid_receipts.append((index, receipt))
            checks.append(
                {
                    "axis": axis_id,
                    "status": receipt["result"]["status"],
                    "context_identity": list(_context_identity(receipt)),
                }
            )

    covered: list[str] = []
    coverage: dict[str, bool] = {}
    for axis in AXES:
        axis_id = axis["axis"]
        statuses = [
            receipt["result"]["status"]
            for _index, receipt in valid_receipts
            if receipt.get("axis") == axis_id
        ]
        coverage[axis_id] = "complete" in statuses
        if coverage[axis_id]:
            covered.append(axis_id)
    missing = [axis["axis"] for axis in AXES if not coverage[axis["axis"]]]

    if capability_result["dispatch"] != "ready":
        status = "blocked"
    elif not missing:
        status = "complete"
    elif valid_receipts:
        status = "partial"
    else:
        status = "blocked"

    return {
        "contract_version": CONTRACT_VERSION,
        "input_digest": plan.get("input_digest"),
        "scope": plan.get("scope"),
        "logical_plan": plan,
        "capability": capability_result,
        "status": status,
        "required_coverage": coverage,
        "covered_axes": covered,
        "missing_axes": missing,
        "receipts": entries,
        "receipt_checks": checks,
        "legacy_inputs": legacy,
        "optional_direct_fallback": {
            "allowed": True,
            "satisfies_required_coverage": False,
            "note": (
                "Direct single-context specialist calls are standalone results; "
                "they do not create independent combined-review coverage."
            ),
        },
    }


def load_json_arg(raw: str, label: str) -> object:
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(label + " is not valid JSON: " + exc.msg) from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    plan_parser = commands.add_parser("plan")
    plan_parser.add_argument("--scope-json", required=True)

    capability_parser = commands.add_parser("capability")
    capability_parser.add_argument("--plan-json", required=True)
    capability_parser.add_argument("--capability-json", required=True)

    assemble_parser = commands.add_parser("assemble")
    assemble_parser.add_argument("--plan-json", required=True)
    assemble_parser.add_argument("--capability-json", required=True)
    assemble_parser.add_argument("--receipts-json", default="[]")
    assemble_parser.add_argument("--legacy-json", default="[]")

    args = parser.parse_args(argv)
    try:
        if args.command == "plan":
            output = build_logical_plan(load_json_arg(args.scope_json, "scope"))
        elif args.command == "capability":
            output = evaluate_capability(
                load_json_arg(args.plan_json, "plan"),
                load_json_arg(args.capability_json, "capability"),
            )
        else:
            output = assemble_report(
                load_json_arg(args.plan_json, "plan"),
                load_json_arg(args.capability_json, "capability"),
                load_json_arg(args.receipts_json, "receipts"),
                load_json_arg(args.legacy_json, "legacy"),
            )
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}, sort_keys=True), file=sys.stderr)
        return 2
    print(json.dumps(output, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
