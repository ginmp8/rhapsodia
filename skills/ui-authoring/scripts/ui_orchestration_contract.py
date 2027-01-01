#!/usr/bin/env python3
"""Deterministic UI Authoring routing and shared-contract helpers.

This helper does not define a competing plan or evidence schema. It reuses the
shared dynamic-workflow-plan/v1 and orchestration-evidence/v1 validators by
skill-relative path and never fabricates workers, receipts, or traces.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True

HELPER_CONTRACT = "ui-authoring-routing/v1"
SHARED_SCRIPTS_DIR = (
    Path(__file__).resolve().parents[2] / "adaptive-workflow-orchestration" / "scripts"
)
DYNAMIC_VALIDATOR_PATH = SHARED_SCRIPTS_DIR / "validate_dynamic_workflow.py"
EVIDENCE_VALIDATOR_PATH = SHARED_SCRIPTS_DIR / "validate_orchestration_evidence.py"

REGISTRY = (
    {
        "axis_id": "surface-design",
        "skill": "ui-surface-design",
        "ownership": (
            "component composition, layout/positioning, design tokens/theme/"
            "design-system consistency, typography/spacing/color, responsive structure"
        ),
    },
    {
        "axis_id": "interaction-accessibility",
        "skill": "ui-interaction-accessibility",
        "ownership": (
            "accessible interaction, keyboard/focus/dialog/filter flows, deterministic "
            "loading/empty/error/retry/populated states, motion/reduced motion, "
            "responsive interaction, rendered interaction evidence"
        ),
    },
    {
        "axis_id": "visual-validation",
        "skill": "perceptual-validation",
        "ownership": "bounded comparable visual evidence only; review stays with code-review",
    },
)
AXES_BY_ID = {axis["axis_id"]: axis for axis in REGISTRY}
AXIS_ORDER = tuple(axis["axis_id"] for axis in REGISTRY)
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
REVIEW_OWNED_SKILLS = frozenset(
    {
        "code-review",
        "code-standards-review",
        "pr-spec-delta-review",
        "audit-spec-implementation",
        "spec-criteria-extractor",
        "secure-code-review",
    }
)
REVIEW_OWNED_AXIS_IDS = frozenset(
    {"review", "standards", "spec", "ui-review", "visual-review", "code-review"}
)
REVIEW_INTENTS = frozenset(
    {
        "review",
        "review-only",
        "independent-review",
        "self-review",
        "self-approval",
        "self approval",
        "approval",
        "approve",
        "code-review",
    }
)
REVIEW_REQUEST_KEYS = (
    "review",
    "is_review",
    "review_only",
    "review_request",
    "self_review",
    "self_approval",
    "approve",
    "approval",
    "review_owner",
    "review_axis",
    "standards_axis",
    "spec_axis",
)
REQUIRED_SCOPE_FIELDS = ("repository", "base", "head", "diff_identity")
REVIEW_NOUN_PATTERN = (
    r"(?:ui/ux|ux/ui|ui|ux|user[- ]experience|user[- ]interface|front-?end|"
    r"interface|design|usability|interaction|layout|accessibility|visual|code)"
)
REVIEW_COMPOUND_RE = re.compile(
    r"\b" + REVIEW_NOUN_PATTERN + r"[- ]review\b"
)
REVIEW_TEXT_PATTERNS = (
    re.compile(r"\bself[- ]?review(?:ing|ed)?\b"),
    re.compile(r"\bself[- ]?approv(?:e|al|ing|ed)?\b"),
    re.compile(
        r"\bindependent(?:ly)?(?:\s+[a-z0-9][a-z0-9/&'_-]*){0,4}\s+"
        r"review(?:ing|ed)?\b"
    ),
    re.compile(r"\breview[- ]only\b"),
    re.compile(r"\breview\s+and\s+approv(?:e|al)\b"),
    re.compile(r"\bapprove\s+(?:this|the)\b"),
    re.compile(
        r"\b(?:perform|run|conduct|do|execute)"
        r"(?:\s+(?!not\b|never\b)[a-z0-9][a-z0-9/&'_-]*){0,5}\s+"
        r"review(?:ing|ed)?\b"
    ),
    re.compile(
        r"^(?:please\s+)?(?:can you\s+|could you\s+|would you\s+|"
        r"we need to\s+|i need you to\s+|you should\s+)?review\b"
    ),
    re.compile(
        r"\breview\s+(?:the|this|that|our|my|your|a|an|all|any|these|those|"
        r"existing|new|redesigned|updated|current)\b"
    ),
    re.compile(r"\b(?:review|standards|spec)\s+axis\b"),
    re.compile(r"\b(?:review|standards|spec)(?:/(?:review|standards|spec))+\s+axis\b"),
    re.compile(r"\b(?:review|standards|spec)\s+owner\b"),
)
NEGATED_REVIEW_PREFIX_RE = re.compile(
    r"(?:\b(?:not|never|no|without|avoid|don't|dont)\s+"
    r"(?:[a-z0-9][a-z0-9/&'_-]*\s+){0,3})$"
)
STRUCTURED_INTENT_KEYS = frozenset(
    {"request_type", "intent", "purpose", "task_type", "mode"}
)
REQUIRED_CAPABILITIES = ("read-context", "invoke-specialist-agent", "isolated-context")
OPTIONAL_CAPABILITIES = ("parallelize-independent-work",)


class ContractError(ValueError):
    """Raised for invalid or rejected requests/results."""

    def __init__(self, errors: list[dict[str, str]] | dict[str, str]):
        self.errors = [errors] if isinstance(errors, dict) else list(errors)
        super().__init__("; ".join(item.get("message", "") for item in self.errors))


class InputError(ValueError):
    """Raised for malformed CLI input."""


def _error(code: str, path: str, message: str) -> dict[str, str]:
    return {"code": code, "path": path, "message": message}


def canonical_json(value: object) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def digest_hex(value: object) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def _is_review_owned(value: object) -> bool:
    if not isinstance(value, str):
        return False
    token = value.strip().lower()
    if not token:
        return False
    if token in REVIEW_OWNED_SKILLS or token in REVIEW_OWNED_AXIS_IDS:
        return True
    if token in REVIEW_INTENTS or "review" in token or "approval" in token:
        return True
    if token in {"standards", "spec"} or token.startswith(("standards-", "spec-")):
        return True
    return token.endswith(("-standards", "-spec"))


def _load_shared_module(path: Path, name: str, function_name: str) -> object:
    try:
        if path.is_symlink() or not path.is_file():
            raise FileNotFoundError("shared orchestration validator is unavailable")
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            raise ImportError("shared orchestration validator cannot be loaded")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        if not callable(getattr(module, function_name, None)):
            raise AttributeError(
                "shared orchestration validator lacks callable " + function_name
            )
        return module
    except ContractError:
        raise
    except Exception as exc:
        raise ContractError(
            _error(
                "SHARED_VALIDATOR_UNAVAILABLE",
                "$.shared_validator",
                "shared orchestration validator unavailable (" + path.name + "): " + str(exc),
            )
        ) from exc


def _has_review_intent(text: str, *, structured: bool = False) -> bool:
    normalized = " ".join(text.split()).lower()
    if not normalized:
        return False
    if (
        normalized in REVIEW_INTENTS
        or "self-approv" in normalized
        or "self approv" in normalized
        or "independent review" in normalized
        or "independently review" in normalized
    ):
        return True
    if REVIEW_COMPOUND_RE.fullmatch(normalized):
        return True
    if structured and REVIEW_COMPOUND_RE.search(normalized):
        return True
    for pattern in REVIEW_TEXT_PATTERNS:
        for match in pattern.finditer(normalized):
            prefix = normalized[: match.start()][-80:]
            if NEGATED_REVIEW_PREFIX_RE.search(prefix):
                continue
            return True
    return False


def _request_review_errors(request: dict) -> list[dict[str, str]]:
    errors: list[dict[str, str]] = []
    for key in (
        "request_type",
        "intent",
        "purpose",
        "task_type",
        "mode",
        "objective",
        "goal",
        "summary",
        "description",
        "task",
    ):
        value = request.get(key)
        if (
            isinstance(value, str)
            and value.strip()
            and _has_review_intent(value, structured=key in STRUCTURED_INTENT_KEYS)
        ):
            errors.append(
                _error(
                    "REVIEW_OWNERSHIP",
                    "$." + key,
                    "ui-authoring does not own review, standards, spec, or self-approval requests",
                )
            )
    for key in REVIEW_REQUEST_KEYS:
        value = request.get(key)
        if key in request and value not in (None, False, "", []):
            errors.append(
                _error(
                    "REVIEW_OWNERSHIP",
                    "$." + key,
                    "review, standards, spec, and self-approval ownership belongs to code-review owners",
                )
            )
    return errors


def _optional_fallback_authorized(request: dict, axis: dict) -> bool:
    if axis.get("fallback_authorized") is True:
        return True
    for key in ("optional_direct_fallback", "optional_direct_fallback_authorized"):
        if request.get(key) is True:
            return True
    authorization = request.get("authorization")
    return (
        isinstance(authorization, dict)
        and authorization.get("optional_direct_fallback") is True
    )


def _validate_scope_value(scope: object) -> dict | None:
    if scope is None:
        return None
    if not isinstance(scope, dict) or not scope:
        raise ContractError(_error("SCOPE", "$.scope", "scope must be a non-empty object"))
    try:
        canonical_json(scope)
    except (TypeError, ValueError) as exc:
        raise ContractError(
            _error("SCOPE", "$.scope", "scope must be canonical JSON: " + str(exc))
        ) from exc
    return scope


def _scope_has_required_fields(scope: object) -> bool:
    return (
        isinstance(scope, dict)
        and bool(scope)
        and all(
            isinstance(scope.get(key), str) and bool(scope.get(key, "").strip())
            for key in REQUIRED_SCOPE_FIELDS
        )
    )


def _validate_input_value(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not SHA256_RE.fullmatch(value):
        raise ContractError(
            _error(
                "INPUT_DIGEST",
                "$.input_sha256",
                "input_sha256 must be 64 lowercase hexadecimal characters",
            )
        )
    return value


def _parse_axis_entry(
    entry: object,
    index: int,
    request: dict,
    errors: list[dict[str, str]],
) -> dict | None:
    path = f"$.axes[{index}]"
    if isinstance(entry, str):
        raw: dict = {"axis_id": entry}
    elif isinstance(entry, dict):
        raw = dict(entry)
    else:
        errors.append(_error("AXIS_SHAPE", path, "axis must be a string or object"))
        return None
    axis_id = raw.get("axis_id", raw.get("axis"))
    if not isinstance(axis_id, str) or not axis_id.strip():
        errors.append(_error("AXIS_ID", path + ".axis_id", "axis_id must be non-empty"))
        return None
    axis_id = axis_id.strip()
    if _is_review_owned(axis_id):
        errors.append(
            _error(
                "REVIEW_OWNERSHIP",
                path + ".axis_id",
                "review, standards, and spec ownership belongs to code-review owners and cannot be a UI axis",
            )
        )
        return None
    spec = AXES_BY_ID.get(axis_id)
    if spec is None:
        errors.append(
            _error(
                "AXIS_UNKNOWN",
                path + ".axis_id",
                "axis must be one of the canonical UI registry entries",
            )
        )
        return None
    skill = raw.get("skill")
    if skill is not None:
        if not isinstance(skill, str) or not skill.strip():
            errors.append(_error("AXIS_SKILL", path + ".skill", "skill must be non-empty"))
        elif _is_review_owned(skill):
            errors.append(
                _error(
                    "REVIEW_OWNERSHIP",
                    path + ".skill",
                    "review, standards, and spec ownership belongs to code-review owners and cannot be a UI axis",
                )
            )
        elif skill.strip() != spec["skill"]:
            errors.append(
                _error(
                    "AXIS_SKILL_MISMATCH",
                    path + ".skill",
                    f"axis {axis_id} requires specialist {spec['skill']}",
                )
            )
    applicability = raw.get("applicability", "applicable")
    if applicability not in {"applicable", "not-applicable", "unknown"}:
        errors.append(
            _error("APPLICABILITY", path + ".applicability", "unsupported applicability")
        )
    elif applicability != "applicable":
        errors.append(
            _error(
                "AXIS_APPLICABILITY",
                path + ".applicability",
                "UI requests may declare only applicable axes; resolve not-applicable or unknown applicability before routing",
            )
        )
    mode = raw.get("mode", "REQUIRED")
    if mode not in {"REQUIRED", "OPTIONAL"}:
        errors.append(_error("MODE", path + ".mode", "mode must be REQUIRED or OPTIONAL"))
    fallback_policy = raw.get("fallback_policy", "none")
    if fallback_policy not in {"none", "direct-specialist"}:
        errors.append(
            _error(
                "FALLBACK_POLICY",
                path + ".fallback_policy",
                "fallback_policy must be none or direct-specialist",
            )
        )
    elif mode == "REQUIRED" and fallback_policy != "none":
        errors.append(
            _error(
                "REQUIRED_FALLBACK",
                path + ".fallback_policy",
                "REQUIRED axes cannot use direct-specialist fallback",
            )
        )
    separation = raw.get("executor_separation", "distinct-native-executor")
    if separation not in {"distinct-native-executor", "same-executor-allowed"}:
        errors.append(
            _error(
                "EXECUTOR_SEPARATION",
                path + ".executor_separation",
                "unsupported executor separation policy",
            )
        )
    elif (
        mode == "REQUIRED"
        and applicability == "applicable"
        and separation != "distinct-native-executor"
    ):
        errors.append(
            _error(
                "REQUIRED_EXECUTOR_SEPARATION",
                path + ".executor_separation",
                "applicable REQUIRED axes require distinct-native-executor",
            )
        )
    authorized = _optional_fallback_authorized(request, raw)
    if (
        mode == "OPTIONAL"
        and fallback_policy == "direct-specialist"
        and not authorized
    ):
        errors.append(
            _error(
                "OPTIONAL_FALLBACK_UNAUTHORIZED",
                path + ".fallback_policy",
                "optional direct-specialist fallback needs explicit authorization",
            )
        )
    return {
        "axis_id": axis_id,
        "skill": spec["skill"],
        "applicability": applicability,
        "mode": mode,
        "fallback_policy": fallback_policy,
        "executor_separation": separation,
        "fallback_authorized": bool(authorized) if fallback_policy == "direct-specialist" else False,
    }


def _evaluate_request(request: object) -> dict:
    if not isinstance(request, dict):
        raise ContractError(
            _error("REQUEST_SHAPE", "$", "request must be a JSON object")
        )
    errors: list[dict[str, str]] = []
    errors.extend(_request_review_errors(request))
    raw_axes = request.get("axes")
    if "axes" not in request:
        errors.append(_error("AXES_REQUIRED", "$.axes", "axes are required"))
        raw_axes = []
    elif not isinstance(raw_axes, list):
        errors.append(_error("AXES_SHAPE", "$.axes", "axes must be an array"))
        raw_axes = []
    elif not raw_axes:
        errors.append(_error("AXES_EMPTY", "$.axes", "axes must not be empty"))

    scope = None
    input_sha = None
    scope_provided = "scope" in request and request.get("scope") is not None
    input_provided = "input_sha256" in request and request.get("input_sha256") is not None
    if scope_provided:
        try:
            scope = _validate_scope_value(request.get("scope"))
        except ContractError as exc:
            errors.extend(exc.errors)
    if input_provided:
        try:
            input_sha = _validate_input_value(request.get("input_sha256"))
        except ContractError as exc:
            errors.extend(exc.errors)

    objective = request.get("objective")
    request_id = request.get("request_id", "ui-orchestration")
    if not isinstance(request_id, str) or not request_id.strip():
        errors.append(_error("REQUEST_ID", "$.request_id", "request_id must be non-empty"))
    if objective is not None and (
        not isinstance(objective, str) or not objective.strip()
    ):
        errors.append(
            _error("OBJECTIVE", "$.objective", "objective must be a non-empty string")
        )
    max_items = request.get("max_items")
    if max_items is not None and (
        isinstance(max_items, bool) or not isinstance(max_items, int) or max_items < 1
    ):
        errors.append(
            _error("MAX_ITEMS", "$.max_items", "max_items must be a positive integer")
        )
    write_scope = request.get("write_scope")
    if write_scope is not None:
        if (
            not isinstance(write_scope, list)
            or not write_scope
            or any(not isinstance(item, str) or not item.strip() for item in write_scope)
            or len(set(write_scope)) != len(write_scope)
        ):
            errors.append(
                _error(
                    "WRITE_SCOPE",
                    "$.write_scope",
                    "write_scope must be a non-empty array of unique non-empty strings",
                )
            )

    declarations: list[dict] = []
    seen: set[str] = set()
    for index, entry in enumerate(raw_axes):
        parsed = _parse_axis_entry(entry, index, request, errors)
        if parsed is None:
            continue
        if parsed["axis_id"] in seen:
            errors.append(
                _error(
                    "AXIS_DUPLICATE",
                    f"$.axes[{index}].axis_id",
                    "axis ids must be unique",
                )
            )
            continue
        seen.add(parsed["axis_id"])
        declarations.append(parsed)

    applicable = [
        axis for axis in declarations if axis["applicability"] == "applicable"
    ]
    if len(applicable) >= 2:
        if not scope_provided:
            errors.append(
                _error(
                    "SCOPE_REQUIRED",
                    "$.scope",
                    "composed UI requests require an explicit frozen scope",
                )
            )
        elif isinstance(scope, dict) and not _scope_has_required_fields(scope):
            errors.append(
                _error(
                    "SCOPE_FIELDS",
                    "$.scope",
                    "scope requires non-empty string keys repository, base, head, and diff_identity",
                )
            )
        if not input_provided:
            errors.append(
                _error(
                    "INPUT_DIGEST",
                    "$.input_sha256",
                    "composed UI requests require an explicit input_sha256 digest",
                )
            )
        if write_scope is None:
            errors.append(
                _error(
                    "WRITE_SCOPE",
                    "$.write_scope",
                    "composed UI requests require an explicit write_scope array",
                )
            )

    if errors:
        raise ContractError(errors)

    if not applicable:
        raise ContractError(
            _error("AXES_EMPTY", "$.axes", "at least one applicable axis is required")
        )
    applicable.sort(key=lambda axis: AXIS_ORDER.index(axis["axis_id"]))
    for axis in applicable:
        axis["scope"] = scope
        axis["input_sha256"] = input_sha
    return {
        "request": request,
        "scope": scope,
        "input_sha256": input_sha,
        "applicable": applicable,
        "objective": objective.strip() if isinstance(objective, str) else None,
        "request_id": request_id.strip(),
        "max_items": max_items,
        "write_scope": write_scope,
    }


def _route_from_evaluated(evaluated: dict) -> dict:
    applicable = evaluated["applicable"]
    axis_ids = [axis["axis_id"] for axis in applicable]
    required_axes = [
        axis["axis_id"] for axis in applicable if axis["mode"] == "REQUIRED"
    ]
    optional_axes = [
        axis["axis_id"] for axis in applicable if axis["mode"] == "OPTIONAL"
    ]
    direct = len(applicable) == 1
    if not direct and not required_axes:
        raise ContractError(
            _error(
                "NO_REQUIRED_AXES",
                "$.axes",
                "composed UI authoring requires at least one applicable REQUIRED axis",
            )
        )
    route = "direct-single-axis" if direct else "composed-native"
    result = {
        "contract": HELPER_CONTRACT,
        "route": route,
        "axes": axis_ids,
        "axis_declarations": applicable,
        "required_axes": required_axes,
        "optional_axes": optional_axes,
        "worker_required": not direct,
        "plan_required": not direct,
        "sidecar_required": not direct,
        "composed_coverage": not direct,
        "scope": evaluated["scope"],
        "input_sha256": evaluated["input_sha256"],
    }
    if direct:
        result["notice"] = (
            "Direct single-axis UI authoring does not create or claim a worker "
            "plan or orchestration-evidence sidecar."
        )
    else:
        result["optional_direct_fallback"] = {
            "allowed": any(
                axis["mode"] == "OPTIONAL"
                and axis["fallback_policy"] == "direct-specialist"
                and axis["fallback_authorized"]
                for axis in applicable
            ),
            "degraded": True,
            "satisfies_required_coverage": False,
        }
        result["notice"] = (
            "Composed UI authoring requires observed distinct native workers for "
            "applicable REQUIRED axes; structural helper output never verifies host execution."
        )
    return result


def route_request(request: object) -> dict:
    evaluated = _evaluate_request(request)
    return _route_from_evaluated(evaluated)


def build_ui_plan(request: object) -> dict:
    evaluated = _evaluate_request(request)
    routed = _route_from_evaluated(evaluated)
    if routed["route"] == "direct-single-axis":
        return {
            "contract": HELPER_CONTRACT,
            "route": "direct-single-axis",
            "axes": routed["axes"],
            "worker_required": False,
            "plan_required": False,
            "sidecar_required": False,
            "composed_coverage": False,
            "plan": None,
            "notice": (
                "Direct single-axis UI authoring does not produce a worker plan "
                "or orchestration-evidence sidecar."
            ),
        }

    raw = evaluated["request"]
    applicable = evaluated["applicable"]
    axis_ids = [axis["axis_id"] for axis in applicable]
    request_id = evaluated["request_id"]
    objective = evaluated["objective"] or (
        "Compose frontend UI authoring for applicable axes: " + ", ".join(axis_ids)
    )
    scope = evaluated["scope"]
    input_sha = evaluated["input_sha256"]
    write_scope = evaluated["write_scope"]
    max_items = evaluated["max_items"] or max(1, len(axis_ids))
    max_parallel = max(1, len(axis_ids))
    design_axes = [axis_id for axis_id in axis_ids if axis_id != "visual-validation"]
    design_max_parallel = max(1, len(design_axes))

    design_id = "design-evidence"
    writer_id = "writer"
    verify_id = "visual-validation"
    synthesis_id = "synthesis"
    has_visual = "visual-validation" in axis_ids

    design_stage = {
        "id": design_id,
        "mode": "parallel",
        "depends_on": [],
        "work_source": "ui-authoring:design-evidence:" + ",".join(design_axes),
        "effects": "read-only",
        "read_set": (
            ["frozen-scope:" + input_sha]
            + ["axis:" + axis_id for axis_id in design_axes]
        ),
        "write_set": [],
        "max_parallel": design_max_parallel,
        "output_contract": (
            "read-only per-axis design and evidence plans for applicable "
            "non-visual analysis UI axes; visual validation runs only in the "
            "post-writer verify stage"
        ),
        "isolation": "host-native",
        "on_failure": "stop",
    }
    writer_stage = {
        "id": writer_id,
        "mode": "single",
        "depends_on": [design_id],
        "work_source": "ui-authoring:single-writer",
        "effects": "mutating",
        "read_set": [design_id, "frozen-scope:" + input_sha],
        "write_set": list(write_scope),
        "max_parallel": 1,
        "output_contract": (
            "single-writer UI implementation preserving per-axis handoff evidence"
        ),
        "isolation": "serial",
        "on_failure": "stop",
    }
    stages = [design_stage, writer_stage]
    synthesis_depends = [writer_id]
    if has_visual:
        verify_stage = {
            "id": verify_id,
            "mode": "verify",
            "depends_on": [writer_id],
            "work_source": "ui-authoring:visual-validation:perceptual-validation",
            "effects": "read-only",
            "read_set": [writer_id, "comparable-visual-captures"],
            "write_set": [],
            "max_parallel": 1,
            "output_contract": (
                "bounded comparable visual evidence from perceptual-validation; "
                "no UI review ownership or self-approval"
            ),
            "isolation": "host-native",
            "on_failure": "stop",
        }
        stages.append(verify_stage)
        synthesis_depends.append(verify_id)
    synthesis_stage = {
        "id": synthesis_id,
        "mode": "synthesize",
        "depends_on": synthesis_depends,
        "work_source": "ui-authoring:synthesis",
        "effects": "read-only",
        "read_set": list(synthesis_depends) + [design_id],
        "write_set": [],
        "max_parallel": 1,
        "output_contract": (
            "separate axis evidence synthesis and ui-authoring handoff; "
            "independent frozen-diff review remains code-review"
        ),
        "isolation": "shared-readonly",
        "on_failure": "stop",
    }
    stages.append(synthesis_stage)

    plan = {
        "contract": "dynamic-workflow-plan/v1",
        "workflow_id": request_id,
        "objective": objective,
        "authority": {"owner": "ui-authoring", "write_scope": list(write_scope)},
        "coverage": {
            "work_source": "ui-authoring-request:" + request_id,
            "enumeration": "static",
            "max_items": max_items,
        },
        "stages": stages,
        "runtime": {
            "plan_owner": "runtime-script",
            "intermediate_state": "runtime-external",
            "resumption_semantics": "none",
            "deterministic_replay_required": True,
        },
        "budgets": {
            "max_workers": max_parallel,
            "max_parallel": max_parallel,
            "max_total_agents": max_parallel + 2,
            "max_rounds": 2,
            "max_retries_per_unit": 1,
        },
        "verification": {
            "oracle_priority": "deterministic-first",
            "independent_critic": False,
            "same_model_independence_claim": False,
            "unverified_claim_policy": "mark-unverified",
        },
        "termination": {
            "success_predicate": (
                "all applicable REQUIRED axes have structurally complete evidence "
                "and single-writer synthesis is reported without unverified host claims"
            ),
            "no_progress_rounds": 1,
            "on_budget_exhaustion": "stop",
        },
        "capabilities": {
            "required": list(REQUIRED_CAPABILITIES),
            "optional": list(OPTIONAL_CAPABILITIES),
        },
        "evidence": {
            "input_identity": "sha256:" + input_sha,
            "planner_identity": "ui-authoring",
            "evaluator_identity": (
                "deterministic-first-structural; independent-review-owner:code-review"
            ),
        },
    }

    validator = _load_shared_module(
        DYNAMIC_VALIDATOR_PATH,
        "ui_authoring_shared_validate_dynamic_workflow",
        "validate",
    )
    result = validator.validate(plan)
    if not isinstance(result, dict) or result.get("status") != "pass":
        shared = result.get("errors") if isinstance(result, dict) else None
        codes = []
        if isinstance(shared, list):
            codes = sorted(
                {
                    str(item.get("code", "UNKNOWN"))
                    for item in shared
                    if isinstance(item, dict)
                }
            )
        raise ContractError(
            _error(
                "PLAN_INVALID",
                "$",
                "shared dynamic-workflow-plan validator rejected the generated plan: "
                + (", ".join(codes) if codes else "invalid result"),
            )
        )
    return plan


def _guard_errors(
    sidecar: object, accepted_evaluated: dict | None = None
) -> list[dict[str, str]]:
    errors: list[dict[str, str]] = []
    if not isinstance(sidecar, dict):
        return errors

    plan = sidecar.get("workflow_plan")
    if not isinstance(plan, dict) or plan.get("contract") != "dynamic-workflow-plan/v1":
        errors.append(
            _error(
                "WORKFLOW_PLAN_CONTRACT",
                "$.workflow_plan.contract",
                "composed UI evidence requires workflow_plan.contract == "
                "dynamic-workflow-plan/v1",
            )
        )

    ledger = sidecar.get("domain_ledger")
    if isinstance(ledger, dict):
        if ledger.get("owner_skill") != "ui-authoring":
            errors.append(
                _error(
                    "LEDGER_OWNER",
                    "$.domain_ledger.owner_skill",
                    "composed UI evidence requires domain_ledger.owner_skill == ui-authoring",
                )
            )

    axes = sidecar.get("axes")
    if not isinstance(axes, list):
        return errors
    axis_dicts = [axis for axis in axes if isinstance(axis, dict)]
    by_id: dict[str, dict] = {}
    for index, axis in enumerate(axes):
        path = f"$.axes[{index}]"
        if not isinstance(axis, dict):
            continue
        axis_id = axis.get("axis_id")
        skill = axis.get("skill")
        if _is_review_owned(axis_id) or _is_review_owned(skill):
            errors.append(
                _error(
                    "REVIEW_OWNERSHIP",
                    path,
                    "review, standards, and spec ownership belongs to code-review "
                    "owners and cannot be a UI axis or skill",
                )
            )
        spec = AXES_BY_ID.get(axis_id) if isinstance(axis_id, str) else None
        if spec is None:
            if not _is_review_owned(axis_id):
                errors.append(
                    _error(
                        "AXIS_UNEXPECTED",
                        path + ".axis_id",
                        "ui-authoring allows only surface-design, "
                        "interaction-accessibility, and visual-validation axes",
                    )
                )
            continue
        if axis.get("applicability") != "applicable":
            errors.append(
                _error(
                    "AXIS_APPLICABILITY",
                    path + ".applicability",
                    "composed UI sidecar axes must declare applicability == applicable",
                )
            )
        if axis_id in by_id:
            errors.append(
                _error("AXIS_DUPLICATE", path + ".axis_id", "UI axes must be unique")
            )
        else:
            by_id[axis_id] = axis
        if skill != spec["skill"] and not _is_review_owned(skill):
            errors.append(
                _error(
                    "AXIS_SKILL_MISMATCH",
                    path + ".skill",
                    f"axis {axis_id} requires specialist {spec['skill']}",
                )
            )

    if axis_dicts:
        applicable_dicts = [
            axis for axis in axis_dicts if axis.get("applicability") == "applicable"
        ]
        if len(applicable_dicts) < 2:
            errors.append(
                _error(
                    "AXIS_COUNT",
                    "$.axes",
                    "composed UI evidence requires at least two axes with "
                    "applicability == applicable; use the direct route for one axis",
                )
            )
        scope_values: list[str] = []
        input_values: list[str] = []
        scope_bad = False
        input_bad = False
        for axis in axis_dicts:
            scope = axis.get("scope")
            if not _scope_has_required_fields(scope):
                scope_bad = True
            else:
                try:
                    scope_values.append(canonical_json(scope))
                except (TypeError, ValueError):
                    scope_bad = True
            input_value = axis.get("input_sha256")
            if not isinstance(input_value, str) or not SHA256_RE.fullmatch(input_value):
                input_bad = True
            else:
                input_values.append(input_value)
        if scope_bad:
            errors.append(
                _error(
                    "SCOPE_REQUIRED",
                    "$.axes",
                    "all UI axes require a frozen scope with non-empty repository, "
                    "base, head, and diff_identity",
                )
            )
        elif len(scope_values) != len(axis_dicts) or len(set(scope_values)) != 1:
            errors.append(
                _error(
                    "SCOPE_MISMATCH",
                    "$.axes",
                    "all UI axes must share one frozen non-empty scope",
                )
            )
        if (
            input_bad
            or len(input_values) != len(axis_dicts)
            or len(set(input_values)) != 1
        ):
            errors.append(
                _error(
                    "INPUT_MISMATCH",
                    "$.axes",
                    "all UI axes must share one frozen input_sha256 digest",
                )
            )

        fallback_axes = [
            axis
            for axis in axis_dicts
            if axis.get("fallback_policy") == "direct-specialist"
        ]
        if fallback_axes and accepted_evaluated is None:
            errors.append(
                _error(
                    "FALLBACK_AUTHORIZATION_UNBOUND",
                    "$.axes",
                    "direct-specialist fallback axes require an accepted request "
                    "explicitly authorizing the fallback",
                )
            )
        if accepted_evaluated is not None:
            accepted_applicable = accepted_evaluated.get("applicable", [])
            valid_composed = (
                isinstance(accepted_applicable, list)
                and len(accepted_applicable) >= 2
                and any(axis.get("mode") == "REQUIRED" for axis in accepted_applicable)
            )
            if not valid_composed:
                errors.append(
                    _error(
                        "REQUEST_MISMATCH",
                        "$.accepted_request",
                        "accepted request must route to composed-native",
                    )
                )
            else:
                accepted_by_id = {
                    axis["axis_id"]: axis for axis in accepted_applicable
                }
                side_ids = set(by_id)
                accepted_ids = set(accepted_by_id)
                if side_ids != accepted_ids:
                    errors.append(
                        _error(
                            "REQUEST_MISMATCH",
                            "$.axes",
                            "sidecar axes must exactly match the accepted request "
                            "applicable axes with no missing or extra axes",
                        )
                    )
                ordered_ids = sorted(
                    side_ids,
                    key=lambda item: (
                        AXIS_ORDER.index(item) if item in AXIS_ORDER else len(AXIS_ORDER),
                        item,
                    ),
                )
                for axis_id in ordered_ids:
                    side_axis = by_id[axis_id]
                    accepted_axis = accepted_by_id.get(axis_id)
                    if side_axis.get("fallback_policy") == "direct-specialist":
                        authorized = (
                            accepted_axis is not None
                            and accepted_axis.get("mode") == "OPTIONAL"
                            and accepted_axis.get("fallback_policy")
                            == "direct-specialist"
                            and accepted_axis.get("fallback_authorized") is True
                        )
                        if not authorized:
                            errors.append(
                                _error(
                                    "FALLBACK_UNAUTHORIZED",
                                    "$.axes." + axis_id,
                                    "direct-specialist fallback requires OPTIONAL mode "
                                    "with explicit fallback_authorized true in the "
                                    "accepted request",
                                )
                            )
                    if accepted_axis is None:
                        continue
                    mismatches: list[str] = []
                    for field in ("skill", "mode", "fallback_policy", "input_sha256"):
                        if side_axis.get(field) != accepted_axis.get(field):
                            mismatches.append(field)
                    try:
                        side_scope = canonical_json(side_axis.get("scope"))
                    except (TypeError, ValueError):
                        side_scope = None
                    try:
                        accepted_scope = canonical_json(accepted_axis.get("scope"))
                    except (TypeError, ValueError):
                        accepted_scope = None
                    if side_scope is None or side_scope != accepted_scope:
                        mismatches.append("scope")
                    if mismatches:
                        errors.append(
                            _error(
                                "REQUEST_MISMATCH",
                                "$.axes." + axis_id,
                                "sidecar axis does not match accepted request fields: "
                                + ", ".join(mismatches),
                            )
                        )
    return errors


def _degraded_axes(sidecar: object) -> list[str]:
    if not isinstance(sidecar, dict):
        return []
    axes = sidecar.get("axes")
    if not isinstance(axes, list):
        return []
    degraded = [
        axis["axis_id"]
        for axis in axes
        if isinstance(axis, dict)
        and isinstance(axis.get("axis_id"), str)
        and axis.get("fallback_policy") == "direct-specialist"
    ]
    return sorted(
        degraded,
        key=lambda item: (
            AXIS_ORDER.index(item) if item in AXIS_ORDER else len(AXIS_ORDER),
            item,
        ),
    )


def assemble_shared(sidecar: object, accepted_request: object | None = None) -> dict:
    validator = _load_shared_module(
        EVIDENCE_VALIDATOR_PATH,
        "ui_authoring_shared_validate_orchestration_evidence",
        "validate_document",
    )
    result = dict(validator.validate_document(sidecar))
    accepted_evaluated = None
    if accepted_request is not None:
        accepted_evaluated = _evaluate_request(accepted_request)
    guard_errors = _guard_errors(sidecar, accepted_evaluated)
    if guard_errors:
        result["errors"] = list(result.get("errors", [])) + guard_errors
        result["validation_status"] = "fail"
        result["structural_outcome"] = "invalid"
        result["complete_eligible"] = False
    result["host_execution_verified"] = False
    result["review_owner"] = "code-review"
    result["degraded_axes"] = _degraded_axes(sidecar)
    return result


def _pairs_no_duplicates(pairs: list[tuple[str, object]]) -> dict:
    result: dict = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key: " + key)
        result[key] = value
    return result


def load_json_arg(raw: str, label: str) -> object:
    try:
        return json.loads(
            raw,
            object_pairs_hook=_pairs_no_duplicates,
            parse_constant=lambda value: (_ for _ in ()).throw(
                ValueError("non-finite number: " + value)
            ),
        )
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        raise InputError(label + " is not valid JSON: " + str(exc)) from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    route_parser = commands.add_parser(
        "route", help="Route a UI request to direct single-axis or composed-native."
    )
    route_parser.add_argument("--request-json", required=True)

    plan_parser = commands.add_parser(
        "plan",
        help="Build and validate the shared dynamic plan for composed requests.",
    )
    plan_parser.add_argument("--request-json", required=True)

    shared_parser = commands.add_parser(
        "assemble-shared",
        help=(
            "Validate a shared orchestration-evidence/v1 sidecar with UI guard; "
            "structural validation only and never host execution proof."
        ),
    )
    shared_parser.add_argument("--sidecar-json", required=True)
    shared_parser.add_argument(
        "--request-json",
        help="Accepted UI request JSON binding optional direct-specialist fallbacks.",
    )

    args = parser.parse_args(argv)
    try:
        if args.command == "route":
            output = route_request(load_json_arg(args.request_json, "request"))
            print(json.dumps(output, indent=2, sort_keys=True))
            return 0
        if args.command == "plan":
            output = build_ui_plan(load_json_arg(args.request_json, "request"))
            print(json.dumps(output, indent=2, sort_keys=True))
            return 0
        accepted_request = (
            load_json_arg(args.request_json, "accepted request")
            if args.request_json is not None
            else None
        )
        output = assemble_shared(
            load_json_arg(args.sidecar_json, "sidecar"), accepted_request
        )
        print(json.dumps(output, indent=2, sort_keys=True))
        if output.get("validation_status") == "fail":
            return 1
        return (
            0
            if output.get("structural_outcome") == "complete-eligible"
            and output.get("complete_eligible") is True
            else 2
        )
    except ContractError as exc:
        print(
            json.dumps(
                {"status": "invalid", "errors": exc.errors},
                indent=2,
                sort_keys=True,
            )
        )
        return 1
    except InputError as exc:
        print(json.dumps({"error": str(exc)}, sort_keys=True), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
