"""Deterministic distribution and relationship checks for 0.17.0 source-attributed skills."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = (
    "grilling", "grill-me", "grill-with-docs", "domain-modeling",
    "wayfinder", "retro", "code-review",
)
REVISION = "4ae2317ddb22b046e26455e4f9c9b3aaaf62212d"

class MattPocockAdaptationTests(unittest.TestCase):
    def test_seven_package_roots_have_release_and_source_identity(self):
        for name in SKILLS:
            with self.subTest(skill=name):
                root = ROOT / "skills" / name
                self.assertTrue((root / "SKILL.md").is_file())
                version = "0.2.0" if name == "code-review" else "0.1.2"
                self.assertEqual((root / "VERSION").read_text().strip(), version)
                self.assertIn(f"## [{version}]", (root / "CHANGELOG.md").read_text())
                self.assertIn("## [0.1.2]", (root / "CHANGELOG.md").read_text())
                source = (root / "SOURCE.md").read_text()
                self.assertIn(REVISION, source)
                self.assertIn("mattpocock/skills", source)
                self.assertIn("Reference Git blob SHA", source)
                self.assertFalse((root / "LICENSE-MIT").exists())
                notice = (ROOT / "licenses/third-party/mattpocock-skills-MIT.txt").read_text()
                self.assertIn("MIT License", notice)
                self.assertIn("Matt Pocock", notice)
                self.assertIn("licenses/third-party/mattpocock-skills-MIT.txt", source)
                self.assertTrue((root / "agents/openai.yaml").is_file())
                evals = json.loads((root / "evals/activation-scenarios.json").read_text())
                self.assertEqual(evals["skill"], name)
                self.assertTrue(evals["positive"])
                self.assertTrue(evals["negative"])

    def test_review_specialists_preserve_distinct_origins(self):
        standards = (ROOT / "skills/code-standards-review/SOURCE.md").read_text(encoding="utf-8")
        original = (ROOT / "skills/code-review/SOURCE.md").read_text(encoding="utf-8")
        for pin in (REVISION, "83183e0ad36fd0eef25d37c7e483284b7e34c1f0"):
            self.assertIn(pin, original)
            self.assertIn(pin, standards)
        delta = (ROOT / "skills/pr-spec-delta-review/SOURCE.md").read_text(encoding="utf-8")
        self.assertIn("Original Rhapsodia specialization", delta)
        self.assertIn("skills/code-review", delta)

    def test_portable_frontmatter_and_short_descriptions(self):
        for name in SKILLS:
            with self.subTest(skill=name):
                source = (ROOT / "skills" / name / "SKILL.md").read_text()
                self.assertTrue(source.startswith("---\n"))
                self.assertIn(f"name: {name}\n", source)
                self.assertNotIn("disable-model-invocation:", source)
                match = re.search(r'^description: (.+)$', source, flags=re.MULTILINE)
                self.assertIsNotNone(match)
                description = json.loads(match.group(1))
                self.assertLessEqual(len(description), 500)
                self.assertIn("\n---\n\n#", source)
                self.assertLess(len(source.splitlines()), 101)

    def test_compositions_and_existing_contract_boundaries(self):
        main = lambda name: (ROOT / "skills" / name / "SKILL.md").read_text()
        self.assertIn("explicit alias", main("grill-me").lower())
        self.assertIn("grilling", main("grill-me"))
        self.assertIn("grilling", main("grill-with-docs"))
        self.assertIn("domain-modeling", main("grill-with-docs"))
        self.assertIn("Mago", main("domain-modeling"))
        self.assertIn("Nomia", main("wayfinder"))
        self.assertIn("Magia", main("wayfinder"))
        self.assertIn("Standards", main("code-review"))
        self.assertIn("Spec", main("code-review"))
        self.assertIn("Skill Booster", main("retro"))
        for relative in ("skills/domain-modeling/GLOSSARY-FORMAT.md",
                         "skills/domain-modeling/ADR-FORMAT.md",
                         "skills/code-review/references/smell-baseline.md",
                         "skills/wayfinder/references/map-contract.md"):
            self.assertTrue((ROOT / relative).is_file(), relative)

    def test_release_documents_and_catalog(self):
        d = json.loads((ROOT / "marketplace/catalog.json").read_text())
        self.assertEqual(d["plugin"]["version"], "0.20.1")
        self.assertEqual(d["marketplace"]["version"], "0.20.1")
        readme = (ROOT / "README.md").read_text()
        self.assertIn("76 independently versioned Agent Skills", readme.split("## 0.16.0")[0])
        for path in ("docs/releases/0.17.0.md",
                     "docs/interview-and-decision-workflows.md",
                     "docs/public-source-attribution-audit.md"):
            self.assertTrue((ROOT / path).is_file())

if __name__ == "__main__":
    unittest.main()
