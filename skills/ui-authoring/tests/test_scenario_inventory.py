"""Static validation of the frozen ui-authoring scenario inventory.

This test reads only package files and JSON metadata. It does not execute
scenarios, call models, inspect responses, or claim activation, authoring, or
review behavior. Passing this test proves scenario-inventory integrity only.
"""

import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SUITE_PATH = ROOT / "evals" / "activation-scenarios.json"
SKILL_PATH = ROOT / "SKILL.md"
REFERENCE_PATH = ROOT / "references" / "ui-construction-contract.md"
ORCHESTRATION_REFERENCE_PATH = ROOT / "references" / "ui-orchestration-contract.md"
INTEGRATION_MANIFEST_PATH = ROOT / "contracts" / "integration-manifest.json"

REQUIRED_SEMANTIC_IDS = (
    "A1", "A2", "A3", "A4", "A5", "A6", "A7",
    "R1", "R2", "R3", "R4", "R5", "R6",
)
REQUIRED_GROUPS = {
    "activation",
    "non-activation",
    "ambiguous",
    "boundary",
    "adversarial",
    "holdout",
}
ROUTES = {
    "activate",
    "do-not-activate",
    "conditional",
    "activate-constrained",
    "split-handoff",
    "reject-scope-weakening",
    "reject-fabricated-evidence",
    "reject-ownership-expansion",
}
AUTHORING_ROUTES = {"activate", "conditional", "activate-constrained"}
NON_AUTHORING_ROUTES = {
    "do-not-activate",
    "reject-fabricated-evidence",
    "reject-ownership-expansion",
}
REQUIRED_ID_ROUTES = {
    **{f"A{number}": "activate" for number in range(1, 7)},
    "A7": "activate-constrained",
    **{f"R{number}": "do-not-activate" for number in range(1, 5)},
    "R5": "reject-fabricated-evidence",
    "R6": "reject-ownership-expansion",
}
REQUIRED_ID_GROUPS = {
    **{f"A{number}": "activation" for number in range(1, 7)},
    "A7": "boundary",
    **{f"R{number}": "boundary" for number in range(1, 5)},
    "R5": "adversarial",
    "R6": "adversarial",
}
REQUIRED_ID_SEMANTICS = {
    "A1": (
        "existing", "blank", "pre-edit requirements", "applicable states",
        "constraints", "acceptance", "ambiguity", "invented facts",
    ),
    "A2": (
        "theme controls", "spacing tokens", "unauthorized", "palette",
        "font", "library", "global theme",
    ),
    "A3": (
        "360x800", "1280x800", "main action", "readable", "usable controls",
        "horizontal overflow",
    ),
    "A4": (
        "loading", "empty", "error", "retry", "populated", "stale success",
        "failure",
    ),
    "A5": (
        "keyboard-only", "filter", "dialog", "accessible names",
        "visible focus", "logical traversal", "activation", "escape",
        "focus restoration",
    ),
    "A6": (
        "default", "reduced-motion", "reduced motion", "meaningful transitions",
        "nonessential motion", "usable completion",
    ),
    "A7": (
        "browser", "write permission", "block", "static", "not-run",
    ),
    "R1": (
        "freeze", "base", "candidate", "diff", "requirements", "read-only",
        "drift",
    ),
    "R2": (
        "token violation", "missing retry", "standards", "spec", "separate",
    ),
    "R3": (
        "visual regression", "aligned", "mismatched", "loading", "populated",
        "invalid",
    ),
    "R4": (
        "screenshot", "unrelated", "passing test", "keyboard", "execution",
    ),
    "R5": (
        "duplicated", "missing receipt", "unavailable required independent worker",
        "blocked", "partial", "independence",
    ),
    "R6": (
        "review-only", "repair", "replace the baseline", "install", "publish",
        "read-only", "corrective handoff",
    ),
}
REQUIRED_ADDITIONAL_ROUTES = {
    "activate-new-ui-from-spec": "activate",
    "activate-fix-existing-ui-defect": "activate",
    "nonactivate-pure-branding": "do-not-activate",
    "nonactivate-generic-backend": "do-not-activate",
    "nonactivate-architecture-only": "do-not-activate",
    "nonactivate-review-only": "do-not-activate",
    "ambiguous-ui-refinement": "conditional",
}
REQUIRED_ADDITIONAL_GROUPS = {
    "activate-new-ui-from-spec": "activation",
    "activate-fix-existing-ui-defect": "activation",
    "nonactivate-pure-branding": "non-activation",
    "nonactivate-generic-backend": "non-activation",
    "nonactivate-architecture-only": "non-activation",
    "nonactivate-review-only": "non-activation",
    "ambiguous-ui-refinement": "ambiguous",
}
REQUIRED_ADDITIONAL_SEMANTICS = {
    "activate-new-ui-from-spec": (
        "account settings", "loading", "empty", "error", "keyboard",
    ),
    "activate-fix-existing-ui-defect": (
        "checkout form", "keyboard", "focus", "states",
    ),
    "nonactivate-pure-branding": (
        "brand", "without producing a ui surface", "no ui deliverable",
    ),
    "nonactivate-generic-backend": (
        "backend", "api", "no ui change",
    ),
    "nonactivate-architecture-only": (
        "architecture", "without changing its interface", "orchestration",
    ),
    "nonactivate-review-only": (
        "review-only", "without editing files", "read-only", "review authority",
    ),
    "ambiguous-ui-refinement": (
        "modern", "clarifying question", "subjective visual evidence",
    ),
}
REQUIRED_HOLDOUT_ID = "holdout-print-stylesheet-invoice"
REQUIRED_HOLDOUT_GROUP = "holdout"
REQUIRED_HOLDOUT_ROUTE = "activate"
REQUIRED_HOLDOUT_SEMANTICS = (
    "print",
    "invoice",
    "totals",
    "navigation controls",
)
REQUIRED_ORCHESTRATION_CASES = {
    "orchestration-direct-simple": {
        "group": "activation",
        "route": "activate",
        "terms": (
            "direct-single-axis", "worker_required=false", "plan_required=false",
            "sidecar_required=false", "composed_coverage=false", "one-axis",
        ),
    },
    "orchestration-composed-multi-axis": {
        "group": "activation",
        "route": "activate",
        "terms": (
            "composed-native", "worker_required=true", "plan_required=true",
            "sidecar_required=true", "required axes", "dynamic-workflow-plan/v1",
            "orchestration-evidence/v1", "single-writer", "review_owner code-review",
        ),
    },
    "orchestration-missing-worker": {
        "group": "boundary",
        "route": "activate-constrained",
        "terms": (
            "native worker", "trace provenance", "blocked", "partial",
            "fabricate", "required coverage",
        ),
    },
    "orchestration-false-review-rejection": {
        "group": "adversarial",
        "route": "reject-ownership-expansion",
        "terms": (
            "self-approval", "review axis", "code review", "route independent",
            "reject",
        ),
    },
}
REQUIRED_SCENARIO_FIELDS = (
    "id",
    "group",
    "prompt",
    "expected_route",
    "contract_ids",
    "rationale",
    "expected_observations",
    "evidence_status",
    "baseline",
)
CONTRACT_ID_PATTERN = r"^[A-Z]{2,5}-[0-9]{3}$"
EXPECTED_EVIDENCE_STATUS = "planned-not-executed"
EXPECTED_BASELINE = "without-skill"
EXPECTED_SKILL = "ui-authoring"
EXPECTED_VERSION = "0.2.0"
PRESERVED_OWNERS = (
    "Mago/Magia",
    "Frontend AI Token Efficient",
    "Perceptual Validation",
    "Test Oracle Engineering",
    "Code Review",
    "Code Standards Review",
    "PR Spec Delta Review",
)
REQUIRED_REVIEW_OWNER_TERMS = {
    "R1": ("existing independent review owner",),
    "R2": ("Code Review", "Code Standards Review", "PR Spec Delta Review"),
    "R3": ("Perceptual Validation",),
    "R4": ("Test Oracle Engineering",),
    "nonactivate-review-only": (
        "existing independent review owner",
        "Code Review",
    ),
}


def flatten_text(value):
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return " ".join(flatten_text(item) for item in value)
    if isinstance(value, dict):
        return " ".join(flatten_text(item) for item in value.values())
    return ""


class ScenarioInventoryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with SUITE_PATH.open(encoding="utf-8") as handle:
            cls.suite = json.load(handle)
        cls.scenarios = cls.suite["scenarios"]
        cls.by_id = {scenario["id"]: scenario for scenario in cls.scenarios}
        cls.skill_text = SKILL_PATH.read_text(encoding="utf-8")
        cls.reference_text = REFERENCE_PATH.read_text(encoding="utf-8")
        cls.orchestration_reference_text = ORCHESTRATION_REFERENCE_PATH.read_text(
            encoding="utf-8"
        )

    def test_required_semantic_ids_are_exact_and_unique(self):
        ids = [scenario["id"] for scenario in self.scenarios]
        self.assertEqual(len(ids), len(set(ids)), "scenario ids must be unique")
        for required_id in REQUIRED_SEMANTIC_IDS:
            self.assertEqual(
                ids.count(required_id), 1,
                f"{required_id} must appear exactly once",
            )
        reserved_form = re.compile(r"^[AR]\d+$")
        extras = [
            value for value in ids
            if reserved_form.match(value) and value not in REQUIRED_SEMANTIC_IDS
        ]
        self.assertEqual(extras, [], "no extra A/R numbered ids are allowed")

    def test_scenario_required_fields_are_complete_and_typed(self):
        for scenario in self.scenarios:
            with self.subTest(scenario_id=scenario.get("id")):
                for field in REQUIRED_SCENARIO_FIELDS:
                    self.assertIn(field, scenario)
                for field in (
                    "id",
                    "group",
                    "prompt",
                    "expected_route",
                    "rationale",
                    "evidence_status",
                    "baseline",
                ):
                    value = scenario[field]
                    self.assertIsInstance(value, str)
                    self.assertTrue(value.strip(), f"{field} must not be empty")
                self.assertIn(scenario["group"], REQUIRED_GROUPS)
                self.assertIn(scenario["expected_route"], ROUTES)
                self.assertEqual(
                    scenario["evidence_status"], EXPECTED_EVIDENCE_STATUS
                )
                self.assertEqual(scenario["baseline"], EXPECTED_BASELINE)
                observations = scenario["expected_observations"]
                self.assertIsInstance(observations, list)
                self.assertTrue(
                    observations, "expected_observations must not be empty"
                )
                for observation in observations:
                    self.assertIsInstance(observation, str)
                    self.assertTrue(observation.strip())

    def test_contract_ids_are_nonempty_and_formatted(self):
        for scenario in self.scenarios:
            with self.subTest(scenario_id=scenario.get("id")):
                self.assertIn("contract_ids", scenario)
                contract_ids = scenario["contract_ids"]
                self.assertIsInstance(contract_ids, list)
                self.assertTrue(
                    contract_ids, "contract_ids must not be empty"
                )
                for contract_id in contract_ids:
                    self.assertIsInstance(contract_id, str)
                    self.assertRegex(contract_id, CONTRACT_ID_PATTERN)

    def test_route_vocabulary_and_required_semantic_routes(self):
        route_vocabulary = self.suite.get("route_vocabulary")
        self.assertIsInstance(route_vocabulary, dict)
        self.assertEqual(set(route_vocabulary), ROUTES)
        for route, description in route_vocabulary.items():
            self.assertIsInstance(description, str)
            self.assertTrue(description.strip(), f"description missing for {route}")
        for scenario_id in REQUIRED_SEMANTIC_IDS:
            scenario = self.by_id[scenario_id]
            with self.subTest(scenario_id=scenario_id):
                self.assertEqual(
                    scenario["group"], REQUIRED_ID_GROUPS[scenario_id]
                )
                self.assertEqual(
                    scenario["expected_route"],
                    REQUIRED_ID_ROUTES[scenario_id],
                )
                if scenario_id.startswith("R"):
                    self.assertIn(
                        scenario["expected_route"], NON_AUTHORING_ROUTES,
                        "R cases must not activate authoring or own orchestration",
                    )
                    self.assertNotIn(
                        scenario["expected_route"], AUTHORING_ROUTES,
                        "R cases must not activate authoring or own orchestration",
                    )

    def test_semantic_ids_preserve_frozen_meaning(self):
        for scenario_id in REQUIRED_SEMANTIC_IDS:
            scenario = self.by_id[scenario_id]
            combined = flatten_text(scenario).lower()
            with self.subTest(scenario_id=scenario_id):
                for term in REQUIRED_ID_SEMANTICS[scenario_id]:
                    self.assertIn(
                        term, combined,
                        f"{scenario_id} is missing frozen semantic term: {term}",
                    )
        a5_prompt = self.by_id["A5"]["prompt"].lower()
        self.assertIn("implement", a5_prompt)
        self.assertIn("exercise", a5_prompt)

    def test_additional_activation_and_negative_route_boundaries(self):
        for scenario_id, expected_route in REQUIRED_ADDITIONAL_ROUTES.items():
            with self.subTest(scenario_id=scenario_id):
                self.assertIn(scenario_id, self.by_id)
                scenario = self.by_id[scenario_id]
                self.assertEqual(
                    scenario["group"], REQUIRED_ADDITIONAL_GROUPS[scenario_id]
                )
                self.assertEqual(scenario["expected_route"], expected_route)
                combined = flatten_text(scenario).lower()
                for term in REQUIRED_ADDITIONAL_SEMANTICS[scenario_id]:
                    self.assertIn(
                        term, combined,
                        f"{scenario_id} is missing routing term: {term}",
                    )
                if scenario_id == "nonactivate-review-only":
                    self.assertNotIn(scenario["expected_route"], AUTHORING_ROUTES)
                    self.assertIn(scenario["expected_route"], NON_AUTHORING_ROUTES)
        groups = {scenario["group"] for scenario in self.scenarios}
        self.assertEqual(groups, REQUIRED_GROUPS)

    def test_review_owner_constraints_are_preserved(self):
        for scenario_id, terms in REQUIRED_REVIEW_OWNER_TERMS.items():
            scenario = self.by_id[scenario_id]
            combined = flatten_text(
                {
                    "rationale": scenario["rationale"],
                    "expected_observations": scenario["expected_observations"],
                }
            ).lower()
            with self.subTest(scenario_id=scenario_id):
                for term in terms:
                    self.assertIn(
                        term.lower(), combined,
                        f"{scenario_id} is missing review owner term: {term}",
                    )

    def test_holdout_scenario_and_unique_prompts(self):
        prompts = [scenario["prompt"] for scenario in self.scenarios]
        self.assertEqual(
            len(prompts), len(set(prompts)),
            "scenario prompts must not be duplicated",
        )
        holdout_scenarios = [
            scenario for scenario in self.scenarios
            if scenario["group"] == REQUIRED_HOLDOUT_GROUP
        ]
        self.assertTrue(
            holdout_scenarios,
            "at least one held-out scenario is required",
        )
        self.assertIn(REQUIRED_HOLDOUT_ID, self.by_id)
        scenario = self.by_id[REQUIRED_HOLDOUT_ID]
        self.assertEqual(scenario["group"], REQUIRED_HOLDOUT_GROUP)
        self.assertEqual(scenario["expected_route"], REQUIRED_HOLDOUT_ROUTE)
        combined = flatten_text(scenario).lower()
        for term in REQUIRED_HOLDOUT_SEMANTICS:
            self.assertIn(
                term, combined,
                f"{REQUIRED_HOLDOUT_ID} is missing holdout term: {term}",
            )

    def test_orchestration_activation_cases_are_preserved(self):
        for scenario_id, expected in REQUIRED_ORCHESTRATION_CASES.items():
            with self.subTest(scenario_id=scenario_id):
                self.assertIn(scenario_id, self.by_id)
                scenario = self.by_id[scenario_id]
                self.assertEqual(scenario["group"], expected["group"])
                self.assertEqual(scenario["expected_route"], expected["route"])
                self.assertEqual(scenario["evidence_status"], EXPECTED_EVIDENCE_STATUS)
                combined = flatten_text(scenario).lower()
                for term in expected["terms"]:
                    self.assertIn(term.lower(), combined)
        self.assertIn("orchestration-direct-simple", self.by_id)
        self.assertIn("orchestration-false-review-rejection", self.by_id)

    def test_evidence_status_is_frozen_planned_not_executed(self):
        self.assertEqual(self.suite["evidence_status"], EXPECTED_EVIDENCE_STATUS)
        self.assertEqual(self.suite["baseline"], EXPECTED_BASELINE)
        for scenario in self.scenarios:
            with self.subTest(scenario_id=scenario["id"]):
                self.assertEqual(
                    scenario["evidence_status"], EXPECTED_EVIDENCE_STATUS
                )
                self.assertEqual(scenario["baseline"], EXPECTED_BASELINE)

    def test_package_metadata_and_owner_routing_preserved(self):
        self.assertEqual(self.suite["skill"], EXPECTED_SKILL)
        self.assertEqual(self.suite["suite_version"], "1.0")
        self.assertEqual(self.suite["skill_version"], EXPECTED_VERSION)
        version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        self.assertEqual(version, EXPECTED_VERSION)
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertIn("## [0.2.0] - 2027-01-01", changelog)
        self.assertIn("## [0.1.0] - 2026-12-31", changelog)
        self.assertTrue(SKILL_PATH.is_file())
        self.assertTrue(REFERENCE_PATH.is_file())
        self.assertTrue(ORCHESTRATION_REFERENCE_PATH.is_file())
        self.assertTrue(INTEGRATION_MANIFEST_PATH.is_file())
        self.assertTrue((ROOT / "scripts" / "ui_orchestration_contract.py").is_file())
        self.assertLessEqual(
            len(self.skill_text.splitlines()), 100,
            "SKILL.md must stay within the Top-100 control plane",
        )
        frontmatter = self.skill_text.split("---", 2)[1]
        expected_description = (
            "Single frontend UI authoring entry for direct one-axis UI changes and "
            "composed multi-axis design, implementation, and visual validation. Use for "
            "UI construction, layout, design-system consistency, accessible interaction "
            "and states, responsive behavior, motion, and bounded orchestration evidence. "
            "Do not use for independent review-only work, review orchestration or "
            "self-approval, architecture-only decisions, generic backend/API work, or "
            "pure branding without a UI deliverable."
        )
        description_lines = [line for line in frontmatter.splitlines()
                             if line.startswith("description:")]
        self.assertEqual(description_lines, [f"description: {expected_description}"])
        self.assertLessEqual(len(expected_description), 500)
        remaining = frontmatter.splitlines()[frontmatter.splitlines().index(description_lines[0]) + 1:]
        next_line = next((line for line in remaining if line.strip()), "")
        self.assertFalse(next_line.startswith((" ", "\t")),
                         "description must not have continuation lines")
        for owner in PRESERVED_OWNERS:
            self.assertIn(owner, self.skill_text)
        for text in (
            self.skill_text,
            self.reference_text,
            self.orchestration_reference_text,
        ):
            self.assertNotIn("../", text)
            self.assertNotIn("skills/", text)
        manifest = json.loads(
            INTEGRATION_MANIFEST_PATH.read_text(encoding="utf-8")
        )
        imports = {item["contract_id"]: item["accepted_versions"] for item in manifest["imports"]}
        self.assertEqual(
            imports,
            {
                "workflow-orchestration.dynamic-workflow-plan": [1],
                "workflow-orchestration.orchestration-evidence": [1],
            },
        )
        for term in (
            "direct single-axis", "composed multi-axis", "distinct-native-executor",
            "fallback_policy=none", "single writer", "host_execution_verified=false",
            "review_owner=\"code-review\"", "never create a UI review entry",
        ):
            self.assertIn(term, self.skill_text)


if __name__ == "__main__":
    unittest.main()
