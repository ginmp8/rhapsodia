import importlib.util,json,shutil,subprocess,sys,tempfile,unittest,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
RELEASE="0.21.0"
REVIEW_SPECIALISTS=("code-standards-review","pr-spec-delta-review")
CONTRIBUTION_SPECIALISTS=("contribution-audit-integration","contribution-audit-delivery")
SPECIALISTS=REVIEW_SPECIALISTS+CONTRIBUTION_SPECIALISTS
NEW_SKILLS=(*SPECIALISTS,"ui-surface-design","ui-interaction-accessibility","local-graph-engine","local-graph-explorer","pdf-workbench","runtime-harness","operational-context","reverse-engineering","deep-research-suite","premortem-analysis","causal-flow-comprehension","capability-discovery","software-improvement-loop","archify","archify-review","archify-tuning","audit-spec-implementation","spec-criteria-extractor","implementation-reachability-auditor","causal-behavior-auditor","verification-oracle-auditor","regression-parity-auditor","branch-reconciliation","grilling","grill-me","grill-with-docs","domain-modeling","wayfinder","retro","code-review","deterministic-pr-audit","contribution-audit","application-security-audit","authentication-session-security","authorization-tenant-security","web-input-output-security","api-resource-security","browser-boundary-security","deployment-exposure-security","dependency-supply-chain-security","database-credential-security","skill-orchestration-design")
class Tests(unittest.TestCase):
 def test_catalog_release_matches_current(self):
  d=json.loads((ROOT/"marketplace/catalog.json").read_text());self.assertEqual(d["plugin"]["version"],RELEASE);self.assertEqual(d["marketplace"]["version"],RELEASE)
 def test_current_release_documentation_and_skill_inventory(self):
  self.assertTrue((ROOT/"docs/releases"/f"{RELEASE}.md").is_file())
  self.assertIn(f"`{RELEASE}`",(ROOT/"docs/VERSIONING.md").read_text(encoding="utf-8"))
  self.assertIn(f"yes: {RELEASE}",(ROOT/"docs/JSON_VERSION_INVENTORY.md").read_text(encoding="utf-8"))
  skills=[path for path in (ROOT/"skills").iterdir() if (path/"SKILL.md").is_file()]
  self.assertEqual(len(skills),96)
 def test_review_and_contribution_specialist_packages(self):
  for skill in SPECIALISTS:
   with self.subTest(skill=skill):
    root=ROOT/"skills"/skill
    self.assertEqual((root/"VERSION").read_text(encoding="ascii").strip(),"0.1.0")
    self.assertEqual((root/"CHANGELOG.md").read_text(encoding="utf-8").count("## [0.1.0]"),1)
    self.assertIn(f"name: {skill}\n",(root/"SKILL.md").read_text(encoding="utf-8"))
    cases=json.loads((root/"evals/activation-scenarios.json").read_text(encoding="utf-8"))
    routes={case["expected_route"] for case in cases["scenarios"]}
    self.assertIn("activate",routes)
    self.assertIn("do-not-activate",routes)
 def test_skill_orchestration_design_version_and_gate(self):
  base=ROOT/"skills"/"skill-orchestration-design"
  self.assertEqual((base/"VERSION").read_text(encoding="ascii").strip(),"0.1.0")
  self.assertEqual((base/"CHANGELOG.md").read_text(encoding="utf-8").count("## [0.1.0]"),1)
  self.assertIn("skill-creator-juiced",(base/"SKILL.md").read_text(encoding="utf-8"))
  self.assertIn("skill-booster",(base/"SKILL.md").read_text(encoding="utf-8"))
 def test_readme_declares_current_release(self):
  first=(ROOT/"README.md").read_text(encoding="utf-8").splitlines()[:20];self.assertTrue(any(line.startswith(f"## {RELEASE}") for line in first),first)
 def test_github_release_workflows_use_current_version(self):
  for name in ("helix-release.yml", "runtime-portability.yml"):
   body=(ROOT/".github/workflows"/name).read_text(encoding="utf-8")
   self.assertIn(f"--version {RELEASE}",body,name)
   self.assertIn(f"rhapsodia-{RELEASE}.zip",body,name)
   self.assertNotIn("0.7.0",body,name)
   # A stale pinned version must not silently replace the canonical release gate.
   import re
   pinned=re.findall(r"(?:--(?:package-version|expected-version|version) |rhapsodia-)([0-9]+\.[0-9]+\.[0-9]+)",body)
   self.assertTrue(pinned,name)
   self.assertEqual(set(pinned),{RELEASE},name)
  linux=(ROOT/".github/workflows/helix-release.yml").read_text(encoding="utf-8")
  self.assertIn("test_project_codex_skill_metadata.py",linux)
  self.assertIn("git archive --format=tar HEAD",linux)
 def test_current_release_source_manifest_is_verified(self):
  result=subprocess.run([sys.executable,str(ROOT/"scripts/validate_release_source_manifest.py"),"--version",RELEASE,"--check"],cwd=ROOT,capture_output=True,text=True)
  self.assertEqual(result.returncode,0,result.stdout+result.stderr)
 def test_every_09_feature_skill_has_explicit_semver(self):
  for skill in ("reverse-engineering","deep-research-suite","skill-booster","skill-creator-juiced","skill-token-efficient","skill-benchmark","premortem-analysis"):
   path=ROOT/"skills"/skill
   version=(path/"VERSION").read_text(encoding="ascii").strip()
   self.assertRegex(version,r"^[0-9]+\.[0-9]+\.[0-9]+$")
   self.assertIn(f"## [{version}]",(path/"CHANGELOG.md").read_text(encoding="utf-8"))
 def test_orchestration_evidence_first_tracked_package_version(self):
  path=ROOT/"skills/adaptive-workflow-orchestration"
  self.assertEqual((path/"VERSION").read_text(encoding="ascii").strip(),"0.1.0")
  self.assertIn("## [0.1.0] - 2026-12-30",(path/"CHANGELOG.md").read_text(encoding="utf-8"))
  self.assertIn("first tracked",(path/"CHANGELOG.md").read_text(encoding="utf-8").lower())
  self.assertEqual((ROOT/"skills/application-security-audit/VERSION").read_text(encoding="ascii").strip(),"0.1.0")
 def test_graph_view_contract_is_shared_exactly(self):
  engine=(ROOT/"skills/local-graph-engine/contracts/graph-view-v1.schema.json").read_bytes();viewer=(ROOT/"skills/local-graph-explorer/contracts/graph-view-v1.schema.json").read_bytes();self.assertEqual(engine,viewer)
 def test_release_validator(self):
  r=subprocess.run([sys.executable,str(ROOT/"scripts"/"validate_release_versions.py"),"--expected-version",RELEASE],cwd=ROOT);self.assertEqual(r.returncode,0)
 def test_agent_manifest_check_detects_line_ending_drift(self):
  src=ROOT/"scripts/generate_agent_manifest.py"
  spec=importlib.util.spec_from_file_location("agent_manifest_generator",src)
  generator=importlib.util.module_from_spec(spec)
  spec.loader.exec_module(generator)
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp)
   for relative in (*generator.AGENT_SURFACE,"marketplace/catalog.json","scripts/generate_agent_manifest.py"):
    target=root/relative;target.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(ROOT/relative,target)
   runner=[sys.executable,"-I","-S","-B",str(root/"scripts/generate_agent_manifest.py")]
   result=subprocess.run(runner,cwd=root,capture_output=True,text=True)
   self.assertEqual(result.returncode,0,result.stdout+result.stderr)
   manifest=root/"MANIFEST.json"
   original=manifest.read_bytes()
   self.assertNotIn(b"\r\n",original,"Generator must emit LF on every platform")
   manifest.write_bytes(original.replace(b"\n",b"\r\n"))
   check=subprocess.run([*runner,"--check"],cwd=root,capture_output=True,text=True)
   self.assertNotEqual(check.returncode,0,"Check must catch byte-level EOL drift")

 def test_agent_manifest_paths_use_portable_order(self):
  src=ROOT/"scripts/generate_agent_manifest.py"
  spec=importlib.util.spec_from_file_location("agent_manifest_generator",src)
  generator=importlib.util.module_from_spec(spec)
  spec.loader.exec_module(generator)
  self.assertEqual(generator.DISCOVERY_SKILL_FILES,tuple(sorted(generator.DISCOVERY_SKILL_FILES)))

 def test_release_archive_contains_expected_files(self):
  with tempfile.TemporaryDirectory() as td:
   out=Path(td)/"release.zip"
   r=subprocess.run([sys.executable,str(ROOT/"scripts"/"build_release_archive.py"),"--version",RELEASE,"--output",str(out)],cwd=ROOT,capture_output=True,text=True)
   self.assertEqual(r.returncode,0,r.stdout+r.stderr)
   with zipfile.ZipFile(out) as z:
    names=set(z.namelist())
   self.assertIn(f"rhapsodia-{RELEASE}/.env.example",names)
   self.assertNotIn(f"rhapsodia-{RELEASE}/.env",names)
   for skill in NEW_SKILLS:self.assertIn(f"rhapsodia-{RELEASE}/skills/{skill}/SKILL.md",names)
   for skill in SPECIALISTS:
    for item in ("VERSION","CHANGELOG.md","evals/activation-scenarios.json"):
     self.assertIn(f"rhapsodia-{RELEASE}/skills/{skill}/{item}",names)
   for skill in CONTRIBUTION_SPECIALISTS:
    for item in ("scripts/validate_evidence.py","schemas/evidence-receipt.schema.json"):
     self.assertIn(f"rhapsodia-{RELEASE}/skills/{skill}/{item}",names)
   for path in ("skills/adaptive-workflow-orchestration/scripts/observe_native_execution.py",
                "tests/test_observe_native_execution.py",
                "scripts/project_codex_skill_metadata.py",
                "scripts/codex_metadata_manifest.json",
                "docs/runtime/CODEX-METADATA-PROJECTION.md",
                "docs/releases/0.20.2.md",
                "tests/test_project_codex_skill_metadata.py"):
    self.assertIn(f"rhapsodia-{RELEASE}/{path}",names)
   self.assertFalse(any(".rhapsodia" in Path(name).parts for name in names))
   for skill in ("grilling","grill-me","grill-with-docs","domain-modeling","wayfinder","retro","code-review",*REVIEW_SPECIALISTS):
    self.assertIn(f"rhapsodia-{RELEASE}/skills/{skill}/assets/icon.svg",names)
    self.assertIn(f"rhapsodia-{RELEASE}/skills/{skill}/agents/openai.yaml",names)
if __name__=="__main__":unittest.main()
