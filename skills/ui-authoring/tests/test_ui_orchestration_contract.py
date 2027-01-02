#!/usr/bin/env python3
"""Structural helper/CLI tests for UI Authoring composed orchestration.

All fixtures are synthetic. Tests exercise routing, shared plan validation, and
shared sidecar validation without claiming live native host or browser execution.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PACKAGE_ROOT.parents[1]
SCRIPT = PACKAGE_ROOT / "scripts" / "ui_orchestration_contract.py"
SCENARIOS_PATH = PACKAGE_ROOT / "evals" / "orchestration-scenarios.json"
sys.path.insert(0, str(PACKAGE_ROOT / "scripts"))
import ui_orchestration_contract as uic  # noqa: E402

SCOPE = {
    "repository": "example/repo",
    "base": "a" * 40,
    "head": "b" * 40,
    "diff_identity": "sha256:" + "c" * 64,
}
INPUT_SHA = "d" * 64
AXIS_SKILLS = {
    "surface-design": "ui-surface-design",
    "interaction-accessibility": "ui-interaction-accessibility",
    "visual-validation": "perceptual-validation",
}
ALL_AXES = ("surface-design", "interaction-accessibility", "visual-validation")


def make_axis(
    axis_id: str,
    *,
    scope: dict | None = None,
    input_sha256: str = INPUT_SHA,
    mode: str = "REQUIRED",
    separation: str = "distinct-native-executor",
    fallback: str = "none",
    applicability: str = "applicable",
) -> dict:
    scope = dict(scope or SCOPE)
    skill = AXIS_SKILLS[axis_id]
    axis = {
        "axis_id": axis_id,
        "applicability": applicability,
        "applicability_rationale": f"Synthetic structural fixture for {axis_id}.",
        "mode": mode,
        "skill": skill,
        "scope": scope,
        "input_sha256": input_sha256,
        "logical_task_id": "logical-" + axis_id,
        "dedup_key_sha256": uic.digest_hex(
            {"skill": skill, "scope": scope, "input_sha256": input_sha256}
        ),
        "executor_separation": separation,
        "fallback_policy": fallback,
    }
    if applicability == "not-applicable":
        axis["applicability_evidence"] = {
            "ref": "evidence:" + axis_id,
            "sha256": "e" * 64,
        }
    return axis


def make_attempt(
    axis: dict,
    *,
    attempt_id: str | None = None,
    attempt_number: int = 1,
    route: str = "native-worker",
    executor_id: str | None = None,
    adapter_status: str = "recognized",
    output_status: str = "complete",
    trace: bool = True,
) -> dict:
    native = route == "native-worker"
    return {
        "attempt_id": attempt_id or ("attempt-" + axis["axis_id"]),
        "attempt_number": attempt_number,
        "logical_task_id": axis["logical_task_id"],
        "dedup_key_sha256": axis["dedup_key_sha256"],
        "route": route,
        "native_executor_identity": (
            executor_id or ("native-session-" + axis["axis_id"])
        )
        if native
        else None,
        "adapter_ref": None,
        "adapter_status": adapter_status if native else "not-applicable",
        "trace_evidence": {} if trace else None,
        "output_status": output_status,
        "output_sha256": ("e" if output_status == "complete" else "f") * 64,
    }


def make_result(
    axis: dict,
    *,
    attempts: list[dict] | None = None,
    status: str = "complete",
    reason: str | None = None,
) -> dict:
    if attempts is None:
        attempts = [make_attempt(axis)]
    result = {
        "axis_id": axis["axis_id"],
        "logical_task_id": axis["logical_task_id"],
        "status": status,
        "attempts": attempts,
    }
    if reason is not None:
        result["reason"] = reason
    return result


def seal(document: dict, host: str = "host-ui") -> dict:
    document["axis_plan_sha256"] = uic.digest_hex(document["axes"])
    pin = {
        "host_id": host,
        "adapter_ref": f"adapter:{host}/v1",
        "capability_ref": f"capability:{host}/v1",
        "capability_sha256": hashlib.sha256(host.encode()).hexdigest(),
    }
    payload = {
        **pin,
        "workflow_plan_sha256": document["workflow_plan"]["sha256"],
        "axis_plan_sha256": document["axis_plan_sha256"],
    }
    cell = {"host_id": host, "binding_sha256": uic.digest_hex(payload)}
    document["host_binding"] = {**pin, **cell}
    inputs = {axis["axis_id"]: axis["input_sha256"] for axis in document["axes"]}
    for row in document["axis_results"]:
        for attempt in row["attempts"]:
            attempt.update(cell)
            if attempt["route"] == "native-worker":
                attempt["adapter_ref"] = pin["adapter_ref"]
            else:
                attempt["native_executor_identity"] = None
                attempt["adapter_ref"] = None
                attempt["adapter_status"] = "not-applicable"
            if attempt["trace_evidence"] is not None:
                observed = {
                    **cell,
                    "attempt_id": attempt["attempt_id"],
                    "input_sha256": inputs[row["axis_id"]],
                    "native_executor_identity": attempt["native_executor_identity"],
                    "output_sha256": attempt["output_sha256"],
                }
                attempt["trace_evidence"] = {
                    **observed,
                    "ref": f"trace:{host}:{attempt['attempt_id']}",
                    "sha256": uic.digest_hex({"host": host, **observed}),
                }
    return document


def build_sidecar(
    axis_ids=ALL_AXES,
    *,
    modes=None,
    fallbacks=None,
    separations=None,
    scopes=None,
    inputs=None,
    result_builders=None,
    declared_status="complete",
    owner="ui-authoring",
    scope=None,
    input_sha256=None,
    applicabilities=None,
) -> dict:
    modes = modes or {}
    fallbacks = fallbacks or {}
    separations = separations or {}
    scopes = scopes or {}
    inputs = inputs or {}
    applicabilities = applicabilities or {}
    base_scope = scope or SCOPE
    base_input = input_sha256 or INPUT_SHA
    axes = [
        make_axis(
            axis_id,
            scope=scopes.get(axis_id, base_scope),
            input_sha256=inputs.get(axis_id, base_input),
            mode=modes.get(axis_id, "REQUIRED"),
            fallback=fallbacks.get(axis_id, "none"),
            applicability=applicabilities.get(axis_id, "applicable"),
            separation=separations.get(
                axis_id,
                "same-executor-allowed"
                if modes.get(axis_id) == "OPTIONAL"
                else "distinct-native-executor",
            ),
        )
        for axis_id in axis_ids
    ]
    results = []
    for axis in axes:
        builder = (result_builders or {}).get(axis["axis_id"])
        results.append(builder(axis) if builder else make_result(axis))
    return seal(
        {
            "contract": "orchestration-evidence/v1",
            "workflow_plan": {
                "contract": "dynamic-workflow-plan/v1",
                "ref": "plan:ui-fixture-01",
                "sha256": "1" * 64,
            },
            "domain_ledger": {"owner_skill": owner, "ref": "ledger:ui-fixture-01"},
            "axis_plan_sha256": "",
            "axes": axes,
            "axis_results": results,
            "declared_status": declared_status,
        }
    )


def error_codes(result: dict) -> set[str]:
    return {item["code"] for item in result["errors"]}


def reason_codes(result: dict) -> set[str]:
    return {item["code"] for item in result["reasons"]}


def run_cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-I", "-S", "-B", str(SCRIPT), *args],
        cwd=PACKAGE_ROOT,
        capture_output=True,
        text=True,
        timeout=15,
    )


class RoutingAndPlanTests(unittest.TestCase):
    def test_direct_single_axis_route_claims_no_worker_plan_or_sidecar(self) -> None:
        request = {
            "request_id": "ui-direct-001",
            "scope": SCOPE,
            "input_sha256": INPUT_SHA,
            "axes": ["surface-design"],
        }
        routed = uic.route_request(request)
        self.assertEqual(routed["route"], "direct-single-axis")
        self.assertFalse(routed["worker_required"])
        self.assertFalse(routed["plan_required"])
        self.assertFalse(routed["sidecar_required"])
        self.assertFalse(routed["composed_coverage"])
        self.assertEqual(routed["axes"], ["surface-design"])
        self.assertNotIn("workers", routed)
        run = run_cli("route", "--request-json", json.dumps(request))
        self.assertEqual(run.returncode, 0, run.stderr)
        cli = json.loads(run.stdout)
        self.assertEqual(cli["route"], "direct-single-axis")
        self.assertFalse(cli["worker_required"])
        plan_run = run_cli("plan", "--request-json", json.dumps(request))
        self.assertEqual(plan_run.returncode, 0, plan_run.stderr)
        plan_output = json.loads(plan_run.stdout)
        self.assertEqual(plan_output["route"], "direct-single-axis")
        self.assertIsNone(plan_output["plan"])
        self.assertFalse(plan_output["worker_required"])
        self.assertNotIn("stages", plan_output)

    def test_composed_route_canonicalizes_axes_and_requires_workers(self) -> None:
        request = {
            "request_id": "ui-composed-001",
            "scope": SCOPE,
            "input_sha256": INPUT_SHA,
            "write_scope": ["src/ui/checkout"],
            "axes": ["visual-validation", "interaction-accessibility", "surface-design"],
        }
        routed = uic.route_request(request)
        self.assertEqual(routed["route"], "composed-native")
        self.assertTrue(routed["worker_required"])
        self.assertTrue(routed["plan_required"])
        self.assertTrue(routed["sidecar_required"])
        self.assertTrue(routed["composed_coverage"])
        self.assertEqual(routed["axes"], list(ALL_AXES))
        self.assertEqual(routed["required_axes"], list(ALL_AXES))

    def test_composed_plan_is_validated_by_shared_dynamic_validator(self) -> None:
        request = {
            "request_id": "ui-composed-001",
            "objective": "Compose checkout UI authoring.",
            "scope": SCOPE,
            "input_sha256": INPUT_SHA,
            "write_scope": ["src/ui/checkout"],
            "max_items": 3,
            "axes": ["visual-validation", "surface-design", "interaction-accessibility"],
        }
        plan = uic.build_ui_plan(request)
        self.assertEqual(plan["contract"], "dynamic-workflow-plan/v1")
        self.assertEqual(plan["authority"]["owner"], "ui-authoring")
        self.assertEqual(plan["authority"]["write_scope"], ["src/ui/checkout"])
        self.assertEqual(plan["coverage"]["max_items"], 3)
        stages = {stage["id"]: stage for stage in plan["stages"]}
        self.assertEqual(
            list(stages),
            ["design-evidence", "writer", "visual-validation", "synthesis"],
        )
        self.assertEqual(stages["design-evidence"]["effects"], "read-only")
        self.assertEqual(stages["design-evidence"]["max_parallel"], 2)
        self.assertEqual(
            stages["design-evidence"]["work_source"],
            "ui-authoring:design-evidence:surface-design,interaction-accessibility",
        )
        self.assertIn("frozen-scope:" + INPUT_SHA, stages["design-evidence"]["read_set"])
        self.assertIn("axis:surface-design", stages["design-evidence"]["read_set"])
        self.assertIn(
            "axis:interaction-accessibility", stages["design-evidence"]["read_set"]
        )
        self.assertNotIn(
            "visual-validation",
            " ".join(stages["design-evidence"]["read_set"]),
        )
        self.assertNotIn(
            "visual-validation", stages["design-evidence"]["work_source"]
        )
        self.assertEqual(stages["writer"]["effects"], "mutating")
        self.assertEqual(stages["writer"]["isolation"], "serial")
        self.assertEqual(stages["writer"]["depends_on"], ["design-evidence"])
        self.assertEqual(stages["writer"]["write_set"], ["src/ui/checkout"])
        self.assertEqual(stages["visual-validation"]["effects"], "read-only")
        self.assertEqual(stages["visual-validation"]["depends_on"], ["writer"])
        self.assertEqual(stages["synthesis"]["effects"], "read-only")
        self.assertEqual(
            stages["synthesis"]["depends_on"], ["writer", "visual-validation"]
        )
        budgets = plan["budgets"]
        self.assertLessEqual(budgets["max_parallel"], budgets["max_workers"])
        self.assertLessEqual(budgets["max_workers"], budgets["max_total_agents"])
        self.assertEqual(plan["verification"]["oracle_priority"], "deterministic-first")
        self.assertIs(plan["verification"]["independent_critic"], False)
        self.assertIs(plan["verification"]["same_model_independence_claim"], False)
        self.assertEqual(
            plan["verification"]["unverified_claim_policy"], "mark-unverified"
        )
        self.assertEqual(
            plan["capabilities"]["required"],
            ["read-context", "invoke-specialist-agent", "isolated-context"],
        )
        self.assertIn("parallelize-independent-work", plan["capabilities"]["optional"])
        self.assertEqual(plan["termination"]["on_budget_exhaustion"], "stop")
        validator = uic._load_shared_module(
            uic.DYNAMIC_VALIDATOR_PATH, "ui_test_dynamic_validator", "validate"
        )
        self.assertEqual(validator.validate(plan)["status"], "pass")
        run = run_cli("plan", "--request-json", json.dumps(request))
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout), plan)

    def test_two_axis_composed_plan_omits_visual_verify_stage(self) -> None:
        request = {
            "request_id": "ui-composed-two",
            "scope": SCOPE,
            "input_sha256": INPUT_SHA,
            "write_scope": ["src/ui/settings"],
            "axes": ["surface-design", "interaction-accessibility"],
        }
        plan = uic.build_ui_plan(request)
        ids = [stage["id"] for stage in plan["stages"]]
        self.assertEqual(ids, ["design-evidence", "writer", "synthesis"])
        synthesis = plan["stages"][-1]
        self.assertEqual(synthesis["depends_on"], ["writer"])

    def test_visual_validation_runs_only_post_writer_in_design_stage_excluded(self) -> None:
        request = {
            "request_id": "ui-composed-visual-surface",
            "scope": SCOPE,
            "input_sha256": INPUT_SHA,
            "write_scope": ["src/ui/visual"],
            "axes": ["visual-validation", "surface-design"],
        }
        plan = uic.build_ui_plan(request)
        stages = {stage["id"]: stage for stage in plan["stages"]}
        self.assertEqual(
            list(stages),
            ["design-evidence", "writer", "visual-validation", "synthesis"],
        )
        design = stages["design-evidence"]
        self.assertEqual(design["work_source"], "ui-authoring:design-evidence:surface-design")
        self.assertEqual(design["max_parallel"], 1)
        self.assertEqual(
            design["read_set"],
            ["frozen-scope:" + INPUT_SHA, "axis:surface-design"],
        )
        self.assertNotIn("visual-validation", design["work_source"])
        self.assertNotIn(
            "visual-validation", " ".join(design["read_set"])
        )
        self.assertEqual(stages["visual-validation"]["depends_on"], ["writer"])
        self.assertEqual(
            plan["stages"].index(stages["visual-validation"]),
            plan["stages"].index(stages["writer"]) + 1,
        )
        validator = uic._load_shared_module(
            uic.DYNAMIC_VALIDATOR_PATH,
            "ui_test_visual_post_writer_validator",
            "validate",
        )
        self.assertEqual(validator.validate(plan)["status"], "pass")

    def test_composed_requests_require_explicit_scope_input_write_scope(self) -> None:
        base = {
            "request_id": "ui-composed-required-fields",
            "scope": dict(SCOPE),
            "input_sha256": INPUT_SHA,
            "write_scope": ["src/ui/checkout"],
            "axes": ["surface-design", "interaction-accessibility"],
        }
        missing_scope_field = dict(base)
        missing_scope_field["scope"] = {
            key: value for key, value in SCOPE.items() if key != "diff_identity"
        }
        missing_scope = dict(base)
        del missing_scope["scope"]
        missing_input = dict(base)
        del missing_input["input_sha256"]
        malformed_input = dict(base, input_sha256="A" * 64)
        missing_write = dict(base)
        del missing_write["write_scope"]
        duplicate_write = dict(base, write_scope=["src/ui/checkout", "src/ui/checkout"])
        cases = (
            ("missing-scope-field", missing_scope_field, "SCOPE_FIELDS"),
            ("missing-scope", missing_scope, "SCOPE_REQUIRED"),
            ("missing-input", missing_input, "INPUT_DIGEST"),
            ("malformed-input", malformed_input, "INPUT_DIGEST"),
            ("missing-write-scope", missing_write, "WRITE_SCOPE"),
            ("duplicate-write-scope", duplicate_write, "WRITE_SCOPE"),
        )
        for label, request, code in cases:
            with self.subTest(case=label):
                with self.assertRaises(uic.ContractError) as caught:
                    uic.route_request(request)
                self.assertIn(code, {item["code"] for item in caught.exception.errors})
                with self.assertRaises(uic.ContractError):
                    uic.build_ui_plan(request)
                run = run_cli("route", "--request-json", json.dumps(request))
                self.assertEqual(run.returncode, 1, run.stderr)
                self.assertIn(code, run.stdout)

    def test_invalid_requests_are_rejected(self) -> None:
        cases = (
            ("empty", {"axes": []}, "AXES_EMPTY"),
            ("unknown", {"axes": ["surface-design", "not-an-axis"]}, "AXIS_UNKNOWN"),
            (
                "duplicate",
                {"axes": ["surface-design", "surface-design"]},
                "AXIS_DUPLICATE",
            ),
            (
                "required-fallback",
                {
                    "axes": [
                        "surface-design",
                        {
                            "axis_id": "interaction-accessibility",
                            "fallback_policy": "direct-specialist",
                        },
                    ]
                },
                "REQUIRED_FALLBACK",
            ),
            (
                "unauthorized-optional",
                {
                    "axes": [
                        "surface-design",
                        {
                            "axis_id": "interaction-accessibility",
                            "mode": "OPTIONAL",
                            "fallback_policy": "direct-specialist",
                        },
                    ]
                },
                "OPTIONAL_FALLBACK_UNAUTHORIZED",
            ),
            (
                "not-applicable",
                {
                    "scope": SCOPE,
                    "input_sha256": INPUT_SHA,
                    "write_scope": ["src/ui/checkout"],
                    "axes": [
                        "surface-design",
                        {
                            "axis_id": "interaction-accessibility",
                            "applicability": "not-applicable",
                        },
                    ],
                },
                "AXIS_APPLICABILITY",
            ),
            (
                "unknown-applicability",
                {
                    "scope": SCOPE,
                    "input_sha256": INPUT_SHA,
                    "write_scope": ["src/ui/checkout"],
                    "axes": [
                        "surface-design",
                        {
                            "axis_id": "interaction-accessibility",
                            "applicability": "unknown",
                        },
                    ],
                },
                "AXIS_APPLICABILITY",
            ),
        )
        for label, request, code in cases:
            with self.subTest(case=label):
                with self.assertRaises(uic.ContractError) as caught:
                    uic.route_request(request)
                self.assertIn(
                    code, {item["code"] for item in caught.exception.errors}
                )
                run = run_cli("route", "--request-json", json.dumps(request))
                self.assertEqual(run.returncode, 1, run.stderr)
                self.assertIn(code, run.stdout)

    def test_authorized_optional_fallback_is_accepted_and_flagged_degraded(self) -> None:
        request = {
            "scope": SCOPE,
            "input_sha256": INPUT_SHA,
            "write_scope": ["src/ui/checkout"],
            "optional_direct_fallback": True,
            "axes": [
                "surface-design",
                {
                    "axis_id": "interaction-accessibility",
                    "mode": "OPTIONAL",
                    "fallback_policy": "direct-specialist",
                },
            ],
        }
        routed = uic.route_request(request)
        self.assertEqual(routed["route"], "composed-native")
        self.assertTrue(routed["optional_direct_fallback"]["allowed"])
        self.assertTrue(routed["optional_direct_fallback"]["degraded"])
        self.assertFalse(
            routed["optional_direct_fallback"]["satisfies_required_coverage"]
        )
        plan = uic.build_ui_plan(request)
        self.assertEqual(plan["contract"], "dynamic-workflow-plan/v1")

    def test_false_review_requests_and_review_owned_axes_are_rejected(self) -> None:
        cases = (
            {"axes": ["surface-design", "review"]},
            {
                "axes": [
                    "surface-design",
                    {"axis_id": "interaction-accessibility", "skill": "code-review"},
                ]
            },
            {"axes": ["surface-design", "interaction-accessibility"], "self_approval": True},
            {"axes": ["surface-design"], "request_type": "independent review"},
            {"axes": ["surface-design", "standards"]},
            {"axes": ["surface-design", "spec"]},
        )
        for index, request in enumerate(cases):
            with self.subTest(case=index):
                with self.assertRaises(uic.ContractError) as caught:
                    uic.route_request(request)
                self.assertIn(
                    "REVIEW_OWNERSHIP",
                    {item["code"] for item in caught.exception.errors},
                )
                run = run_cli("route", "--request-json", json.dumps(request))
                self.assertEqual(run.returncode, 1, run.stderr)
                output = json.loads(run.stdout)
                self.assertIn(
                    "REVIEW_OWNERSHIP",
                    {item["code"] for item in output["errors"]},
                )

    def test_review_intent_in_objective_rejected_but_visual_validation_allowed(self) -> None:
        base = {
            "request_id": "ui-objective-ownership",
            "scope": SCOPE,
            "input_sha256": INPUT_SHA,
            "write_scope": ["src/ui/checkout"],
            "axes": ["surface-design", "interaction-accessibility"],
        }
        rejected = dict(
            base, objective="Independently review and self-approve this UI"
        )
        with self.assertRaises(uic.ContractError) as caught:
            uic.route_request(rejected)
        self.assertIn(
            "REVIEW_OWNERSHIP",
            {item["code"] for item in caught.exception.errors},
        )
        self.assertIn(
            "$.objective",
            {item["path"] for item in caught.exception.errors},
        )
        run = run_cli("route", "--request-json", json.dumps(rejected))
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertIn(
            "REVIEW_OWNERSHIP",
            {item["code"] for item in json.loads(run.stdout)["errors"]},
        )

        allowed = dict(
            base,
            objective="Compose the checkout redesign with bounded visual validation.",
        )
        routed = uic.route_request(allowed)
        self.assertEqual(routed["route"], "composed-native")
        self.assertEqual(uic.build_ui_plan(allowed)["contract"], "dynamic-workflow-plan/v1")
        allowed_across = dict(
            base,
            objective=(
                "Compose the checkout redesign across layout, accessible "
                "interaction, and bounded visual validation."
            ),
        )
        routed_across = uic.route_request(allowed_across)
        self.assertEqual(routed_across["route"], "composed-native")
        self.assertEqual(
            uic.build_ui_plan(allowed_across)["contract"],
            "dynamic-workflow-plan/v1",
        )

    def test_explicit_modified_and_verb_led_review_intents_are_rejected(self) -> None:
        base = {
            "request_id": "ui-review-phrases",
            "scope": SCOPE,
            "input_sha256": INPUT_SHA,
            "write_scope": ["src/ui/checkout"],
            "axes": ["surface-design", "interaction-accessibility"],
        }
        cases = (
            ("ui-review-request-type", {"request_type": "UI review", "axes": ["surface-design"]}),
            ("ux-review-request-type", {"request_type": "UX review", "axes": ["surface-design"]}),
            ("frontend-review", {"request_type": "frontend review", "axes": ["surface-design"]}),
            ("interface-review", {"request_type": "interface review", "axes": ["surface-design"]}),
            ("design-review", {"request_type": "design review", "axes": ["surface-design"]}),
            ("accessibility-review", {"request_type": "accessibility review", "axes": ["surface-design"]}),
            ("visual-review", {"request_type": "visual review", "axes": ["surface-design"]}),
            ("code-review", {"request_type": "code review", "axes": ["surface-design"]}),
            ("independent-ui-review-bare", {"objective": "independent UI review", "axes": ["surface-design"]}),
            (
                "perform-modified-independent-ui-review",
                dict(
                    base,
                    objective="Perform the independent UI review with a read-only reviewer.",
                ),
            ),
            (
                "run-ui-review-and-implement",
                dict(base, objective="Run a UI review and implement the findings."),
            ),
            (
                "execute-modified-review",
                dict(base, objective="Execute a final frontend review of the checkout."),
            ),
        )
        for label, request in cases:
            with self.subTest(case=label):
                with self.assertRaises(uic.ContractError) as caught:
                    uic.route_request(request)
                self.assertIn(
                    "REVIEW_OWNERSHIP",
                    {item["code"] for item in caught.exception.errors},
                )
                run = run_cli("route", "--request-json", json.dumps(request))
                self.assertEqual(run.returncode, 1, run.stderr)
                self.assertIn(
                    "REVIEW_OWNERSHIP",
                    {item["code"] for item in json.loads(run.stdout)["errors"]},
                )

    def test_imperative_review_requests_rejected_and_neutral_or_negated_allowed(self) -> None:
        base = {
            "request_id": "ui-imperative-review",
            "scope": SCOPE,
            "input_sha256": INPUT_SHA,
            "write_scope": ["src/ui/checkout"],
            "axes": ["surface-design", "interaction-accessibility"],
        }
        rejected = (
            ("ux-ui-review-request-type", {"request_type": "UX/UI review", "axes": ["surface-design"]}),
            ("usability-review-request-type", {"request_type": "usability review", "axes": ["surface-design"]}),
            ("interaction-review-request-type", {"request_type": "interaction review", "axes": ["surface-design"]}),
            ("layout-review-request-type", {"request_type": "layout review", "axes": ["surface-design"]}),
            ("review-the-checkout-ui", dict(base, objective="Review the checkout UI")),
            (
                "please-review-this-page",
                dict(base, objective="Please review this page and fix the issues"),
            ),
            (
                "review-redesigned-settings-panel",
                dict(base, objective="Review the redesigned settings panel"),
            ),
        )
        for label, request in rejected:
            with self.subTest(case=label):
                with self.assertRaises(uic.ContractError) as caught:
                    uic.route_request(request)
                self.assertIn(
                    "REVIEW_OWNERSHIP",
                    {item["code"] for item in caught.exception.errors},
                )
                run = run_cli("route", "--request-json", json.dumps(request))
                self.assertEqual(run.returncode, 1, run.stderr)
                self.assertIn(
                    "REVIEW_OWNERSHIP",
                    {item["code"] for item in json.loads(run.stdout)["errors"]},
                )

        allowed = (
            ("implement-ui-review-findings", "Implement the UI review findings."),
            ("apply-design-review-feedback", "Apply the design review feedback."),
            ("negated-review-instruction", "Do not review the UI; only adjust spacing."),
        )
        for label, objective in allowed:
            with self.subTest(case=label):
                routed = uic.route_request(dict(base, objective=objective))
                self.assertEqual(routed["route"], "composed-native")
                self.assertEqual(
                    uic.build_ui_plan(dict(base, objective=objective))["contract"],
                    "dynamic-workflow-plan/v1",
                )

    def test_shared_validator_unavailable_returns_structured_error(self) -> None:
        request = {
            "request_id": "ui-validator-missing",
            "scope": SCOPE,
            "input_sha256": INPUT_SHA,
            "write_scope": ["src/ui/checkout"],
            "axes": ["surface-design", "interaction-accessibility"],
        }
        missing_dynamic = Path("/nonexistent/ui-test/validate_dynamic_workflow.py")
        missing_evidence = Path("/nonexistent/ui-test/validate_orchestration_evidence.py")
        with (
            mock.patch.object(uic, "DYNAMIC_VALIDATOR_PATH", missing_dynamic),
            mock.patch.object(uic, "EVIDENCE_VALIDATOR_PATH", missing_evidence),
        ):
            with self.assertRaises(uic.ContractError) as caught:
                uic.build_ui_plan(request)
            self.assertIn(
                "SHARED_VALIDATOR_UNAVAILABLE",
                {item["code"] for item in caught.exception.errors},
            )
            self.assertTrue(caught.exception.errors[0]["path"])
            self.assertTrue(caught.exception.errors[0]["message"])

            with self.assertRaises(uic.ContractError) as sidecar_caught:
                uic.assemble_shared(build_sidecar())
            self.assertIn(
                "SHARED_VALIDATOR_UNAVAILABLE",
                {item["code"] for item in sidecar_caught.exception.errors},
            )

            for argv, payload in (
                (["plan", "--request-json", json.dumps(request)], None),
                (
                    [
                        "assemble-shared",
                        "--sidecar-json",
                        json.dumps(build_sidecar()),
                    ],
                    None,
                ),
            ):
                buffer = io.StringIO()
                with contextlib.redirect_stdout(buffer):
                    status = uic.main(argv)
                self.assertEqual(status, 1)
                output = json.loads(buffer.getvalue())
                self.assertEqual(output["status"], "invalid")
                self.assertIn(
                    "SHARED_VALIDATOR_UNAVAILABLE",
                    {item["code"] for item in output["errors"]},
                )
                self.assertNotIn("Traceback", buffer.getvalue())

    def test_malformed_cli_json_is_input_error(self) -> None:
        run = run_cli("route", "--request-json", "{not-json")
        self.assertEqual(run.returncode, 2)
        self.assertIn("error", json.loads(run.stderr))

    def test_shared_validator_paths_are_skill_relative(self) -> None:
        self.assertEqual(
            uic.DYNAMIC_VALIDATOR_PATH,
            REPO_ROOT
            / "skills"
            / "adaptive-workflow-orchestration"
            / "scripts"
            / "validate_dynamic_workflow.py",
        )
        self.assertTrue(uic.DYNAMIC_VALIDATOR_PATH.is_file())
        self.assertTrue(uic.EVIDENCE_VALIDATOR_PATH.is_file())


class SharedSidecarTests(unittest.TestCase):
    def test_three_axis_native_sidecar_is_complete_eligible_structural_only(self) -> None:
        sidecar = build_sidecar()
        result = uic.assemble_shared(sidecar)
        self.assertEqual(result["validation_status"], "pass")
        self.assertEqual(result["structural_outcome"], "complete-eligible")
        self.assertTrue(result["complete_eligible"])
        self.assertFalse(result["host_execution_verified"])
        self.assertEqual(result["review_owner"], "code-review")
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["degraded_axes"], [])
        run = run_cli("assemble-shared", "--sidecar-json", json.dumps(sidecar))
        self.assertEqual(run.returncode, 0, run.stderr)
        output = json.loads(run.stdout)
        self.assertEqual(output["structural_outcome"], "complete-eligible")
        self.assertFalse(output["host_execution_verified"])
        self.assertEqual(output["review_owner"], "code-review")
        self.assertEqual(output["degraded_axes"], [])

    def test_legacy_and_v2_workflow_plan_contracts_are_rejected(self) -> None:
        for contract in ("workflow-plan/v1", "workflow-plan/v2"):
            with self.subTest(contract=contract):
                sidecar = build_sidecar()
                sidecar["workflow_plan"]["contract"] = contract
                seal(sidecar)
                result = uic.assemble_shared(sidecar)
                self.assertEqual(result["validation_status"], "fail")
                self.assertEqual(result["structural_outcome"], "invalid")
                self.assertFalse(result["complete_eligible"])
                self.assertIn("WORKFLOW_PLAN_CONTRACT", error_codes(result))
                run = run_cli(
                    "assemble-shared", "--sidecar-json", json.dumps(sidecar)
                )
                self.assertEqual(run.returncode, 1, run.stderr)

    def test_not_applicable_axis_sidecar_invalid_and_not_complete_eligible(self) -> None:
        sidecar = build_sidecar(
            axis_ids=("surface-design", "interaction-accessibility"),
            applicabilities={"interaction-accessibility": "not-applicable"},
        )
        result = uic.assemble_shared(sidecar)
        self.assertEqual(result["validation_status"], "fail")
        self.assertEqual(result["structural_outcome"], "invalid")
        self.assertFalse(result["complete_eligible"])
        self.assertIn("AXIS_APPLICABILITY", error_codes(result))
        self.assertIn("AXIS_COUNT", error_codes(result))
        run = run_cli("assemble-shared", "--sidecar-json", json.dumps(sidecar))
        self.assertEqual(run.returncode, 1, run.stderr)

    def test_missing_native_executor_or_worker_blocks(self) -> None:
        sidecar = build_sidecar()
        attempt = sidecar["axis_results"][0]["attempts"][0]
        attempt["native_executor_identity"] = None
        attempt["trace_evidence"] = None
        result = uic.assemble_shared(sidecar)
        self.assertEqual(result["validation_status"], "pass")
        self.assertEqual(result["structural_outcome"], "blocked")
        self.assertFalse(result["complete_eligible"])
        self.assertFalse(result["host_execution_verified"])
        self.assertIn("EXECUTOR_IDENTITY_MISSING", reason_codes(result))
        self.assertIn("REQUIRED_NATIVE_EVIDENCE_MISSING", reason_codes(result))
        run = run_cli("assemble-shared", "--sidecar-json", json.dumps(sidecar))
        self.assertEqual(run.returncode, 2, run.stderr)
        self.assertEqual(json.loads(run.stdout)["structural_outcome"], "blocked")

        blocked = build_sidecar(
            axis_ids=("surface-design", "interaction-accessibility"),
            result_builders={
                "interaction-accessibility": lambda axis: make_result(
                    axis,
                    attempts=[],
                    status="blocked",
                    reason="native worker unavailable",
                )
            },
        )
        blocked_result = uic.assemble_shared(blocked)
        self.assertEqual(blocked_result["validation_status"], "pass")
        self.assertEqual(blocked_result["structural_outcome"], "blocked")
        self.assertFalse(blocked_result["complete_eligible"])

    def test_missing_trace_is_partial_and_missing_provenance_is_invalid(self) -> None:
        missing_trace = build_sidecar()
        missing_trace["axis_results"][0]["attempts"][0]["trace_evidence"] = None
        result = uic.assemble_shared(missing_trace)
        self.assertEqual(result["validation_status"], "pass")
        self.assertEqual(result["structural_outcome"], "partial")
        self.assertFalse(result["complete_eligible"])
        self.assertFalse(result["host_execution_verified"])
        self.assertIn("TRACE_MISSING", reason_codes(result))
        run = run_cli("assemble-shared", "--sidecar-json", json.dumps(missing_trace))
        self.assertEqual(run.returncode, 2, run.stderr)
        self.assertEqual(json.loads(run.stdout)["structural_outcome"], "partial")

        missing_ledger = build_sidecar()
        del missing_ledger["domain_ledger"]
        ledger_result = uic.assemble_shared(missing_ledger)
        self.assertEqual(ledger_result["validation_status"], "fail")
        self.assertEqual(ledger_result["structural_outcome"], "invalid")
        self.assertIn("FIELD_MISSING", error_codes(ledger_result))
        run = run_cli("assemble-shared", "--sidecar-json", json.dumps(missing_ledger))
        self.assertEqual(run.returncode, 1, run.stderr)

        forged_trace = build_sidecar()
        forged_trace["axis_results"][1]["attempts"][0]["trace_evidence"]["host_id"] = "forged"
        forged_result = uic.assemble_shared(forged_trace)
        self.assertEqual(forged_result["validation_status"], "fail")
        self.assertEqual(forged_result["structural_outcome"], "invalid")
        self.assertIn("TRACE_BINDING_MISMATCH", error_codes(forged_result))

    def test_shared_scope_and_input_mismatches_are_rejected(self) -> None:
        different_scope = {
            axis: dict(SCOPE)
            for axis in ALL_AXES
        }
        different_scope["interaction-accessibility"] = dict(SCOPE, head="f" * 40)
        scope_result = uic.assemble_shared(
            build_sidecar(axis_ids=("surface-design", "interaction-accessibility"), scopes=different_scope)
        )
        self.assertEqual(scope_result["validation_status"], "fail")
        self.assertEqual(scope_result["structural_outcome"], "invalid")
        self.assertIn("SCOPE_MISMATCH", error_codes(scope_result))

        different_inputs = {axis: INPUT_SHA for axis in ALL_AXES}
        different_inputs["interaction-accessibility"] = "f" * 64
        input_result = uic.assemble_shared(
            build_sidecar(axis_ids=("surface-design", "interaction-accessibility"), inputs=different_inputs)
        )
        self.assertEqual(input_result["validation_status"], "fail")
        self.assertEqual(input_result["structural_outcome"], "invalid")
        self.assertIn("INPUT_MISMATCH", error_codes(input_result))

        canonical_order_scope = {
            axis: dict(reversed(list(SCOPE.items())))
            for axis in ("surface-design", "interaction-accessibility")
        }
        equivalent = build_sidecar(
            axis_ids=("surface-design", "interaction-accessibility"),
            scopes=canonical_order_scope,
        )
        self.assertEqual(
            uic.assemble_shared(equivalent)["structural_outcome"],
            "complete-eligible",
        )

    def test_sidecar_arbitrary_or_incomplete_scope_is_rejected(self) -> None:
        arbitrary = {"work_item": "checkout", "ticket": "UI-1"}
        arbitrary_sidecar = build_sidecar(
            axis_ids=("surface-design", "interaction-accessibility"),
            scope=arbitrary,
        )
        arbitrary_result = uic.assemble_shared(arbitrary_sidecar)
        self.assertEqual(arbitrary_result["validation_status"], "fail")
        self.assertEqual(arbitrary_result["structural_outcome"], "invalid")
        self.assertFalse(arbitrary_result["complete_eligible"])
        self.assertIn("SCOPE_REQUIRED", error_codes(arbitrary_result))
        run = run_cli(
            "assemble-shared", "--sidecar-json", json.dumps(arbitrary_sidecar)
        )
        self.assertEqual(run.returncode, 1, run.stderr)

        incomplete_scope = {
            key: value for key, value in SCOPE.items() if key != "base"
        }
        incomplete_sidecar = build_sidecar(
            axis_ids=("surface-design", "interaction-accessibility"),
            scope=incomplete_scope,
        )
        incomplete_result = uic.assemble_shared(incomplete_sidecar)
        self.assertEqual(incomplete_result["validation_status"], "fail")
        self.assertIn("SCOPE_REQUIRED", error_codes(incomplete_result))

    def test_required_and_unauthorized_optional_direct_fallback_block(self) -> None:
        required_direct = build_sidecar(
            axis_ids=("surface-design", "interaction-accessibility"),
            result_builders={
                "surface-design": lambda axis: make_result(
                    axis,
                    attempts=[
                        make_attempt(
                            axis,
                            route="direct-specialist",
                            trace=False,
                            attempt_id="attempt-surface-design",
                        )
                    ],
                )
            },
        )
        required_result = uic.assemble_shared(required_direct)
        self.assertEqual(required_result["validation_status"], "pass")
        self.assertEqual(required_result["structural_outcome"], "blocked")
        self.assertFalse(required_result["complete_eligible"])
        self.assertIn("REQUIRED_DIRECT_ROUTE", reason_codes(required_result))
        self.assertFalse(required_result["host_execution_verified"])

        unauthorized_optional = build_sidecar(
            modes={"visual-validation": "OPTIONAL"},
            fallbacks={"visual-validation": "none"},
            result_builders={
                "visual-validation": lambda axis: make_result(
                    axis,
                    attempts=[
                        make_attempt(
                            axis,
                            route="direct-specialist",
                            trace=False,
                            attempt_id="attempt-visual-validation",
                        )
                    ],
                )
            },
        )
        unauthorized_result = uic.assemble_shared(unauthorized_optional)
        self.assertEqual(unauthorized_result["validation_status"], "pass")
        self.assertEqual(unauthorized_result["structural_outcome"], "blocked")
        self.assertIn("FALLBACK_NOT_ALLOWED", reason_codes(unauthorized_result))

    def _direct_fallback_sidecar(self) -> dict:
        return build_sidecar(
            modes={"visual-validation": "OPTIONAL"},
            fallbacks={"visual-validation": "direct-specialist"},
            result_builders={
                "visual-validation": lambda axis: make_result(
                    axis,
                    attempts=[
                        make_attempt(
                            axis,
                            route="direct-specialist",
                            trace=False,
                            attempt_id="attempt-visual-validation",
                        )
                    ],
                )
            },
        )

    def _fallback_accepted_request(self, *, authorized: bool) -> dict:
        visual_axis: dict = {
            "axis_id": "visual-validation",
            "mode": "OPTIONAL",
            "fallback_policy": "direct-specialist" if authorized else "none",
        }
        request = {
            "request_id": "ui-accepted-fallback",
            "scope": dict(SCOPE),
            "input_sha256": INPUT_SHA,
            "write_scope": ["src/ui/checkout"],
            "axes": ["surface-design", "interaction-accessibility", visual_axis],
        }
        if authorized:
            request["optional_direct_fallback"] = True
        return request

    def test_unbound_direct_fallback_sidecar_is_invalid(self) -> None:
        sidecar = self._direct_fallback_sidecar()
        result = uic.assemble_shared(sidecar)
        self.assertEqual(result["validation_status"], "fail")
        self.assertEqual(result["structural_outcome"], "invalid")
        self.assertFalse(result["complete_eligible"])
        self.assertFalse(result["host_execution_verified"])
        self.assertEqual(result["review_owner"], "code-review")
        self.assertIn("FALLBACK_AUTHORIZATION_UNBOUND", error_codes(result))
        self.assertEqual(result["degraded_axes"], ["visual-validation"])
        run = run_cli("assemble-shared", "--sidecar-json", json.dumps(sidecar))
        self.assertEqual(run.returncode, 1, run.stderr)

    def test_unauthorized_accepted_request_direct_fallback_is_invalid(self) -> None:
        sidecar = self._direct_fallback_sidecar()
        accepted_request = self._fallback_accepted_request(authorized=False)
        result = uic.assemble_shared(sidecar, accepted_request)
        self.assertEqual(result["validation_status"], "fail")
        self.assertEqual(result["structural_outcome"], "invalid")
        self.assertFalse(result["complete_eligible"])
        self.assertIn("FALLBACK_UNAUTHORIZED", error_codes(result))
        self.assertIn("REQUEST_MISMATCH", error_codes(result))
        run = run_cli(
            "assemble-shared",
            "--sidecar-json",
            json.dumps(sidecar),
            "--request-json",
            json.dumps(accepted_request),
        )
        self.assertEqual(run.returncode, 1, run.stderr)

    def test_authorized_accepted_request_matching_axes_is_degraded(self) -> None:
        sidecar = self._direct_fallback_sidecar()
        accepted_request = self._fallback_accepted_request(authorized=True)
        result = uic.assemble_shared(sidecar, accepted_request)
        self.assertEqual(result["validation_status"], "pass")
        self.assertEqual(result["structural_outcome"], "partial")
        self.assertFalse(result["complete_eligible"])
        self.assertFalse(result["host_execution_verified"])
        self.assertEqual(result["review_owner"], "code-review")
        self.assertEqual(result["degraded_axes"], ["visual-validation"])
        self.assertIn("TRACE_MISSING", reason_codes(result))
        run = run_cli(
            "assemble-shared",
            "--sidecar-json",
            json.dumps(sidecar),
            "--request-json",
            json.dumps(accepted_request),
        )
        self.assertEqual(run.returncode, 2, run.stderr)
        output = json.loads(run.stdout)
        self.assertEqual(output["structural_outcome"], "partial")
        self.assertEqual(output["degraded_axes"], ["visual-validation"])
        self.assertFalse(output["host_execution_verified"])
        self.assertEqual(output["review_owner"], "code-review")

    def test_accepted_request_axis_mismatch_is_invalid(self) -> None:
        sidecar = self._direct_fallback_sidecar()
        accepted_request = self._fallback_accepted_request(authorized=True)
        accepted_request["axes"] = ["surface-design", "interaction-accessibility"]
        accepted_request.pop("optional_direct_fallback", None)
        result = uic.assemble_shared(sidecar, accepted_request)
        self.assertEqual(result["validation_status"], "fail")
        self.assertEqual(result["structural_outcome"], "invalid")
        self.assertIn("REQUEST_MISMATCH", error_codes(result))
        self.assertIn("FALLBACK_UNAUTHORIZED", error_codes(result))

    def test_accepted_request_same_axes_field_mismatch_is_invalid(self) -> None:
        sidecar = self._direct_fallback_sidecar()
        scope_request = self._fallback_accepted_request(authorized=True)
        scope_request["scope"] = dict(SCOPE, head="f" * 40)
        input_request = self._fallback_accepted_request(authorized=True)
        input_request["input_sha256"] = "f" * 64
        fallback_request = self._fallback_accepted_request(authorized=True)
        fallback_request["axes"] = [
            "surface-design",
            "interaction-accessibility",
            {
                "axis_id": "visual-validation",
                "mode": "OPTIONAL",
                "fallback_policy": "none",
            },
        ]
        for label, accepted_request in (
            ("scope", scope_request),
            ("input", input_request),
            ("fallback_policy", fallback_request),
        ):
            with self.subTest(case=label):
                result = uic.assemble_shared(sidecar, accepted_request)
                self.assertEqual(result["validation_status"], "fail")
                self.assertEqual(result["structural_outcome"], "invalid")
                self.assertFalse(result["complete_eligible"])
                self.assertIn("REQUEST_MISMATCH", error_codes(result))

    def test_review_owned_axes_and_ledger_owner_are_rejected(self) -> None:
        # Construct review-owned axes directly; make_axis only knows UI axes.
        review_sidecar = seal(
            {
                "contract": "orchestration-evidence/v1",
                "workflow_plan": {
                    "contract": "dynamic-workflow-plan/v1",
                    "ref": "plan:review-fixture",
                    "sha256": "2" * 64,
                },
                "domain_ledger": {
                    "owner_skill": "ui-authoring",
                    "ref": "ledger:review-fixture",
                },
                "axis_plan_sha256": "",
                "axes": [
                    {
                        "axis_id": "review",
                        "applicability": "applicable",
                        "applicability_rationale": "Synthetic false-review fixture.",
                        "mode": "REQUIRED",
                        "skill": "code-review",
                        "scope": dict(SCOPE),
                        "input_sha256": INPUT_SHA,
                        "logical_task_id": "logical-review",
                        "dedup_key_sha256": uic.digest_hex(
                            {
                                "skill": "code-review",
                                "scope": SCOPE,
                                "input_sha256": INPUT_SHA,
                            }
                        ),
                        "executor_separation": "distinct-native-executor",
                        "fallback_policy": "none",
                    },
                    {
                        "axis_id": "standards",
                        "applicability": "applicable",
                        "applicability_rationale": "Synthetic false-review fixture.",
                        "mode": "REQUIRED",
                        "skill": "code-standards-review",
                        "scope": dict(SCOPE),
                        "input_sha256": INPUT_SHA,
                        "logical_task_id": "logical-standards",
                        "dedup_key_sha256": uic.digest_hex(
                            {
                                "skill": "code-standards-review",
                                "scope": SCOPE,
                                "input_sha256": INPUT_SHA,
                            }
                        ),
                        "executor_separation": "distinct-native-executor",
                        "fallback_policy": "none",
                    },
                ],
                "axis_results": [],
                "declared_status": "blocked",
            }
        )
        result = uic.assemble_shared(review_sidecar)
        self.assertEqual(result["validation_status"], "fail")
        self.assertEqual(result["structural_outcome"], "invalid")
        self.assertIn("REVIEW_OWNERSHIP", error_codes(result))
        self.assertEqual(
            sum(1 for item in result["errors"] if item["code"] == "REVIEW_OWNERSHIP"),
            2,
        )
        run = run_cli("assemble-shared", "--sidecar-json", json.dumps(review_sidecar))
        self.assertEqual(run.returncode, 1, run.stderr)

        wrong_owner = build_sidecar(owner="code-review")
        owner_result = uic.assemble_shared(wrong_owner)
        self.assertEqual(owner_result["validation_status"], "fail")
        self.assertEqual(owner_result["structural_outcome"], "invalid")
        self.assertIn("LEDGER_OWNER", error_codes(owner_result))

        wrong_skill = build_sidecar()
        wrong_skill["axes"][0]["skill"] = "code-review"
        wrong_skill["axes"][0]["dedup_key_sha256"] = uic.digest_hex(
            {"skill": "code-review", "scope": SCOPE, "input_sha256": INPUT_SHA}
        )
        seal(wrong_skill)
        skill_result = uic.assemble_shared(wrong_skill)
        self.assertEqual(skill_result["validation_status"], "fail")
        self.assertIn("REVIEW_OWNERSHIP", error_codes(skill_result))

    def test_planned_record_and_single_axis_declaration_are_not_complete(self) -> None:
        planned = build_sidecar(
            axis_ids=("surface-design", "interaction-accessibility"),
            declared_status="planned",
        )
        planned["axis_results"] = []
        seal(planned)
        result = uic.assemble_shared(planned)
        self.assertEqual(result["validation_status"], "pass")
        self.assertEqual(result["structural_outcome"], "planned")
        self.assertFalse(result["complete_eligible"])
        self.assertFalse(result["host_execution_verified"])
        run = run_cli("assemble-shared", "--sidecar-json", json.dumps(planned))
        self.assertEqual(run.returncode, 2, run.stderr)

        single = build_sidecar(axis_ids=("surface-design",))
        single_result = uic.assemble_shared(single)
        self.assertEqual(single_result["validation_status"], "fail")
        self.assertEqual(single_result["structural_outcome"], "invalid")
        self.assertIn("AXIS_COUNT", error_codes(single_result))

    def test_non_ui_axis_and_wrong_skill_are_rejected(self) -> None:
        wrong_axis = build_sidecar(axis_ids=("surface-design", "interaction-accessibility"))
        wrong_axis["axes"][0]["axis_id"] = "other-axis"
        wrong_axis["axis_results"][0]["axis_id"] = "other-axis"
        seal(wrong_axis)
        axis_result = uic.assemble_shared(wrong_axis)
        self.assertEqual(axis_result["structural_outcome"], "invalid")
        self.assertIn("AXIS_UNEXPECTED", error_codes(axis_result))

        mismatched = build_sidecar(axis_ids=("surface-design", "interaction-accessibility"))
        mismatched["axes"][0]["skill"] = "ui-interaction-accessibility"
        mismatched["axes"][0]["dedup_key_sha256"] = uic.digest_hex(
            {
                "skill": "ui-interaction-accessibility",
                "scope": SCOPE,
                "input_sha256": INPUT_SHA,
            }
        )
        seal(mismatched)
        mismatch_result = uic.assemble_shared(mismatched)
        self.assertEqual(mismatch_result["structural_outcome"], "invalid")
        self.assertIn("AXIS_SKILL_MISMATCH", error_codes(mismatch_result))


class OrchestrationScenarioInventoryTests(unittest.TestCase):
    ROUTE_EXPECTED_KEYS = {
        "route",
        "worker_required",
        "plan_required",
        "sidecar_required",
        "composed_coverage",
        "required_axes",
    }
    SIDECAR_EXPECTED_KEYS = {
        "structural_outcome",
        "complete_eligible",
        "host_execution_verified",
        "review_owner",
    }

    def test_all_structural_scenario_records_are_executed(self) -> None:
        suite = json.loads(SCENARIOS_PATH.read_text(encoding="utf-8"))
        self.assertEqual(suite["skill"], "ui-authoring")
        self.assertEqual(suite["skill_version"], "0.2.0")
        self.assertEqual(suite["evidence_status"], "structural-fixture-executed")
        self.assertIn("no live", suite["notes"].lower())
        self.assertIn("host_execution_verified", suite["notes"])
        self.assertIn("every scenario record is executed", suite["notes"].lower())
        scenarios = {item["id"]: item for item in suite["scenarios"]}
        self.assertEqual(len(suite["scenarios"]), len(scenarios))
        self.assertEqual(
            set(scenarios),
            {
                "ui-orchestration-direct-simple",
                "ui-orchestration-composed-native",
                "ui-orchestration-missing-worker",
                "ui-orchestration-missing-provenance",
                "ui-orchestration-false-review",
            },
        )
        validator = uic._load_shared_module(
            uic.DYNAMIC_VALIDATOR_PATH,
            "ui_test_scenario_dynamic_validator",
            "validate",
        )
        executed: set[str] = set()
        for scenario_id, scenario in scenarios.items():
            with self.subTest(scenario=scenario_id):
                self.assertEqual(
                    scenario["evidence_status"], "structural-fixture-executed"
                )
                execution = scenario["execution"]
                expected = scenario["expected"]
                self.assertIn(
                    execution, {"route", "route-plan-sidecar", "route-rejected"}
                )
                if execution == "route-rejected":
                    with self.assertRaises(uic.ContractError) as caught:
                        uic.route_request(scenario["request"])
                    self.assertTrue(expected["rejected"])
                    self.assertIn(
                        expected["error_code"],
                        {item["code"] for item in caught.exception.errors},
                    )
                    self.assertEqual(expected["review_owner"], "code-review")
                    executed.add(scenario_id)
                    continue

                routed = uic.route_request(scenario["request"])
                for key in self.ROUTE_EXPECTED_KEYS & set(expected):
                    self.assertEqual(routed[key], expected[key], f"{scenario_id}:{key}")
                if execution == "route-plan-sidecar":
                    plan = uic.build_ui_plan(scenario["request"])
                    self.assertEqual(
                        plan["contract"],
                        expected.get(
                            "plan_contract", "dynamic-workflow-plan/v1"
                        ),
                    )
                    self.assertEqual(plan["contract"], "dynamic-workflow-plan/v1")
                    self.assertEqual(validator.validate(plan)["status"], "pass")
                    self.assertEqual(scenario["fixture"], "ui-native-sidecar")
                    mutation = scenario["mutation"]
                    sidecar = build_sidecar(
                        tuple(scenario["request"]["axes"]),
                        scope=scenario["request"]["scope"],
                        input_sha256=scenario["request"]["input_sha256"],
                    )
                    if mutation == "remove-native-worker":
                        attempt = sidecar["axis_results"][0]["attempts"][0]
                        attempt["native_executor_identity"] = None
                        attempt["trace_evidence"] = None
                    elif mutation == "remove-trace-provenance":
                        sidecar["axis_results"][0]["attempts"][0][
                            "trace_evidence"
                        ] = None
                    elif mutation != "none":
                        self.fail(f"unknown sidecar mutation: {mutation}")
                    result = uic.assemble_shared(sidecar)
                    for key in self.SIDECAR_EXPECTED_KEYS & set(expected):
                        self.assertEqual(
                            result[key], expected[key], f"{scenario_id}:{key}"
                        )
                    self.assertFalse(result["host_execution_verified"])
                    self.assertEqual(result["review_owner"], "code-review")
                    if mutation == "none":
                        self.assertTrue(result["complete_eligible"])
                        self.assertEqual(
                            result["structural_outcome"], "complete-eligible"
                        )
                    elif mutation == "remove-native-worker":
                        self.assertIn(
                            "EXECUTOR_IDENTITY_MISSING", reason_codes(result)
                        )
                        self.assertIn(
                            "REQUIRED_NATIVE_EVIDENCE_MISSING", reason_codes(result)
                        )
                    elif mutation == "remove-trace-provenance":
                        self.assertIn("TRACE_MISSING", reason_codes(result))
                executed.add(scenario_id)
        self.assertEqual(executed, set(scenarios))


class ContractDocumentationTests(unittest.TestCase):
    def test_documents_read_only_composed_axes_single_writer_and_post_writer_visual(self) -> None:
        skill_text = (PACKAGE_ROOT / "SKILL.md").read_text(encoding="utf-8")
        reference_text = (
            PACKAGE_ROOT / "references" / "ui-orchestration-contract.md"
        ).read_text(encoding="utf-8")
        combined = " ".join((skill_text + "\n" + reference_text).split()).lower()
        for term in (
            "read-only design/evidence",
            "must not edit files",
            "single writer",
            "ui-authoring/magia",
            "post-writer",
            "assemble-shared --request-json",
            "workflow_plan.contract",
            "fallback_authorization_unbound",
            "fallback_unauthorized",
            "request_mismatch",
            "axis_applicability",
            "scope_required",
        ):
            self.assertIn(term, combined, f"missing contract term: {term}")


if __name__ == "__main__":
    unittest.main()
