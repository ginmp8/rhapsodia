# HK03 projection regression test candidate
import hashlib
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POLICY_SCRIPT = ROOT / "scripts" / "project_opencode_policy.py"

_spec = importlib.util.spec_from_file_location(
    "_project_opencode_policy_under_test", POLICY_SCRIPT
)
policy_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(policy_mod)

read_implicit_policy = policy_mod.read_implicit_policy
project_skill_bytes = policy_mod.project_skill_bytes


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _split_frontmatter(data: bytes):
    if data.startswith(b"---\r\n"):
        pos = 5
    elif data.startswith(b"---\n"):
        pos = 4
    else:
        raise AssertionError("missing canonical frontmatter opening")
    while True:
        lf = data.find(b"\n", pos)
        if lf == -1:
            if data[pos:] in (b"---", b"---\r"):
                return data[:pos], data[pos:]
            raise AssertionError("missing canonical frontmatter closing")
        raw = data[pos:lf]
        if raw in (b"---", b"---\r"):
            return data[:pos], data[pos:]
        pos = lf + 1


class ProjectOpenCodePolicyTests(unittest.TestCase):
    def test_canonical_skills_projection_and_idempotence(self):
        yaml_files = sorted((ROOT / "skills").glob("*/agents/openai.yaml"))
        skill_files = sorted((ROOT / "skills").glob("*/SKILL.md"))
        self.assertEqual(len(yaml_files), 86)
        self.assertEqual(len(skill_files), 93)

        policies = {}
        for path in yaml_files:
            skill = path.parent.parent.name
            policies[skill] = read_implicit_policy(path.read_bytes())

        self.assertEqual(sum(v is True for v in policies.values()), 74)
        self.assertEqual(sum(v is None for v in policies.values()), 9)
        self.assertEqual(sum(v is False for v in policies.values()), 3)
        self.assertEqual(
            {skill for skill, value in policies.items() if value is False},
            {"grill-me", "grill-with-docs", "retro"},
        )

        changed = []
        for path in skill_files:
            skill = path.parent.name
            original = path.read_bytes()
            value = policies.get(skill)
            projected = project_skill_bytes(
                original, value, _sha256(original)
            )
            self.assertEqual(
                project_skill_bytes(projected, value, _sha256(projected)),
                projected,
                f"projection is not idempotent for {skill}",
            )
            if projected == original:
                continue
            changed.append(skill)
            original_fm, original_body = _split_frontmatter(original)
            projected_fm, projected_body = _split_frontmatter(projected)
            self.assertEqual(
                projected_body,
                original_body,
                f"body changed for {skill}",
            )
            nl = b"\r\n" if original.startswith(b"---\r\n") else b"\n"
            allowed = (
                b"  opencode/autoinvoke: false" + nl,
                b"metadata:" + nl + b"  opencode/autoinvoke: false" + nl,
            )
            matched = False
            for insertion in allowed:
                start = 0
                while True:
                    idx = projected_fm.find(insertion, start)
                    if idx == -1:
                        break
                    if (
                        projected_fm[:idx]
                        + projected_fm[idx + len(insertion):]
                        == original_fm
                    ):
                        matched = True
                        break
                    start = idx + 1
                if matched:
                    break
            self.assertTrue(
                matched, f"unexpected frontmatter change for {skill}"
            )

        self.assertEqual(len(changed), 3)
        self.assertEqual(
            set(changed), {"grill-me", "grill-with-docs", "retro"}
        )
        self.assertEqual(len(skill_files) - len(changed), 90)

    def test_synthetic_rejections_and_flags(self):
        base = (
            b"---\nname: demo\ndescription: Demo\nmetadata:\n"
            b'  version: "3.2"\n---\n# Body\n'
        )
        with self.assertRaises(ValueError):
            project_skill_bytes(base, True, "0" * 64)
        with self.assertRaises(ValueError):
            project_skill_bytes(
                b"not-a-skill\n", True, _sha256(b"not-a-skill\n")
            )

        for bad_yaml in (
            b"policy:\n  allow_implicit_invocation: yes\n",
            b'policy:\n  allow_implicit_invocation: "false"\n',
            b"policy:\n  allow_implicit_invocation: true\n"
            b"  allow_implicit_invocation: false\n",
        ):
            with self.subTest(bad_yaml=bad_yaml):
                with self.assertRaises(ValueError):
                    read_implicit_policy(bad_yaml)

        duplicate = (
            b"---\nname: demo\ndescription: Demo\nmetadata:\n"
            b'  version: "3.2"\n'
            b"  opencode/autoinvoke: false\n"
            b"  opencode/autoinvoke: false\n---\n"
        )
        invalid = (
            b"---\nname: demo\ndescription: Demo\nmetadata:\n"
            b"  opencode/autoinvoke: yes\n---\n"
        )
        conflict = (
            b"---\nname: demo\ndescription: Demo\nmetadata:\n"
            b"  opencode/autoinvoke: false\n"
            b"disable-model-invocation: false\n---\n"
        )
        optin = (
            b"---\nname: demo\ndescription: Demo\nmetadata:\n"
            b"  opencode/autoinvoke: true\n---\n"
        )
        optout = (
            b"---\nname: demo\ndescription: Demo\nmetadata:\n"
            b"  opencode/autoinvoke: false\n---\n"
        )
        for label, data, value in (
            ("duplicate", duplicate, True),
            ("invalid", invalid, True),
            ("conflict", conflict, True),
            ("optin-policy-false", optin, False),
            ("optout-policy-true", optout, True),
        ):
            with self.subTest(label=label):
                with self.assertRaises(ValueError):
                    project_skill_bytes(data, value, _sha256(data))

    def test_legacy_opt_out_and_crlf(self):
        legacy_meta = (
            b"---\nname: demo\ndescription: Demo\nmetadata:\n"
            b'  version: "3.2"\n'
            b"disable-model-invocation: true\n---\n# Body\n"
        )
        self.assertEqual(
            project_skill_bytes(legacy_meta, False, _sha256(legacy_meta)),
            b"---\nname: demo\ndescription: Demo\nmetadata:\n"
            b'  version: "3.2"\n'
            b"  opencode/autoinvoke: false\n"
            b"disable-model-invocation: true\n---\n# Body\n",
        )
        for value in (True, None):
            with self.subTest(policy=value):
                with self.assertRaises(ValueError):
                    project_skill_bytes(
                        legacy_meta, value, _sha256(legacy_meta)
                    )

        legacy_plain = (
            b"---\nname: demo\ndescription: Demo\n"
            b"disable-model-invocation: true\n---\nBody\n"
        )
        self.assertEqual(
            project_skill_bytes(
                legacy_plain, False, _sha256(legacy_plain)
            ),
            b"---\nname: demo\ndescription: Demo\n"
            b"disable-model-invocation: true\n"
            b"metadata:\n  opencode/autoinvoke: false\n---\nBody\n",
        )

        crlf_meta = (
            b"---\r\nname: demo\r\ndescription: Demo\r\nmetadata:\r\n"
            b'  version: "3.2"\r\n'
            b"disable-model-invocation: true\r\n---\r\nBody\r\n"
        )
        expected_crlf_meta = (
            b"---\r\nname: demo\r\ndescription: Demo\r\nmetadata:\r\n"
            b'  version: "3.2"\r\n'
            b"  opencode/autoinvoke: false\r\n"
            b"disable-model-invocation: true\r\n---\r\nBody\r\n"
        )
        crlf_plain = (
            b"---\r\nname: demo\r\ndescription: Demo\r\n"
            b"disable-model-invocation: true\r\n---\r\nBody\r\n"
        )
        expected_crlf_plain = (
            b"---\r\nname: demo\r\ndescription: Demo\r\n"
            b"disable-model-invocation: true\r\n"
            b"metadata:\r\n  opencode/autoinvoke: false\r\n"
            b"---\r\nBody\r\n"
        )
        for data, expected in (
            (crlf_meta, expected_crlf_meta),
            (crlf_plain, expected_crlf_plain),
        ):
            with self.subTest(crlf=data):
                projected = project_skill_bytes(
                    data, False, _sha256(data)
                )
                self.assertEqual(projected, expected)
                stripped = projected.replace(b"\r\n", b"")
                self.assertNotIn(b"\n", stripped)
                self.assertNotIn(b"\r", stripped)

    def test_escaped_complex_duplicate_and_name_boundaries(self):
        rejected_yaml = (
            (
                "escaped-root-and-flag",
                b'"\\x70olicy":\n'
                b'  "\\x61llow_implicit_invocation": false\n',
            ),
            (
                "true-plus-escaped-duplicate-root",
                b"policy:\n  allow_implicit_invocation: true\n"
                b'"\\x70olicy":\n  allow_implicit_invocation: false\n',
            ),
            (
                "explicit-complex-root-key",
                b"? [policy]\n: allow_implicit_invocation: false\n",
            ),
            (
                "duplicated-interface",
                b"interface:\n  display_name: Demo\n"
                b"interface:\n  short_description: Demo\n",
            ),
            ("unknown-root", b"unknown: value\n"),
        )
        for label, data in rejected_yaml:
            with self.subTest(label=label):
                with self.assertRaises(ValueError):
                    read_implicit_policy(data)

        invalid_name = (
            b"---\nname: {first: demo}\ndescription: Demo\n---\n# Body\n"
        )
        with self.subTest(label="invalid-name-mapping"):
            with self.assertRaises(ValueError):
                project_skill_bytes(
                    invalid_name, True, _sha256(invalid_name)
                )

        canonical = b"---\nname: demo\ndescription: Demo\n---\n# Body\n"
        with self.subTest(label="valid-canonical-name"):
            self.assertEqual(
                project_skill_bytes(canonical, True, _sha256(canonical)),
                canonical,
            )
        positive = b"policy:\n  allow_implicit_invocation: true\n"
        with self.subTest(label="positive-policy"):
            self.assertIs(read_implicit_policy(positive), True)

    def test_bare_cr_and_description_positive_boundaries(self):
        bare_cr = b"---\r\nname: demo\r\ndescription: Demo\rmetadata: {}\r\n---\r\n"
        with self.subTest(label="bare-cr-in-crlf-line"):
            with self.assertRaisesRegex(
                ValueError, "bare carriage return in frontmatter"
            ):
                project_skill_bytes(bare_cr, True, _sha256(bare_cr))

        for label, data in (
            (
                "description-mapping",
                b"---\nname: demo\ndescription: {first: Demo}\n---\n# Body\n",
            ),
            (
                "description-null",
                b"---\nname: demo\ndescription: null\n---\n# Body\n",
            ),
            (
                "description-comment-only",
                b"---\nname: demo\ndescription: # comment\n---\n# Body\n",
            ),
        ):
            with self.subTest(label=label):
                with self.assertRaisesRegex(
                    ValueError, "malformed description field"
                ):
                    project_skill_bytes(data, True, _sha256(data))

        for label, data in (
            (
                "quoted-description-colon",
                b'---\nname: demo\ndescription: "Use: safely"\n---\n# Body\n',
            ),
            (
                "plain-description",
                b"---\nname: demo\ndescription: Plain demo\n---\n# Body\n",
            ),
            (
                "folded-description",
                b"---\nname: demo\ndescription: >-\n  Folded demo\n"
                b"---\n# Body\n",
            ),
        ):
            with self.subTest(label=label):
                self.assertEqual(
                    project_skill_bytes(data, True, _sha256(data)), data
                )

        crlf = (
            b"---\r\nname: demo\r\ndescription: Demo\r\nmetadata:\r\n"
            b'  version: "3.2"\r\n---\r\n# Body\r\n'
        )
        expected = (
            b"---\r\nname: demo\r\ndescription: Demo\r\nmetadata:\r\n"
            b'  version: "3.2"\r\n  opencode/autoinvoke: false\r\n'
            b"---\r\n# Body\r\n"
        )
        with self.subTest(label="crlf-positive-preserves-body"):
            projected = project_skill_bytes(crlf, False, _sha256(crlf))
            self.assertEqual(projected, expected)
            self.assertEqual(
                _split_frontmatter(projected)[1],
                _split_frontmatter(crlf)[1],
            )

    def test_invalid_controls_rejected_and_crlf_body_nul_preserved(self):
        rejected = (
            (
                "plain-description-nul",
                b"---\nname: demo\ndescription: De\x00mo\n---\n# Body\n",
            ),
            (
                "folded-description-nul",
                b"---\nname: demo\ndescription: >-\n"
                b"  Folded\x00 demo\n---\n# Body\n",
            ),
            (
                "frontmatter-esc",
                b"---\nname: demo\ndescription: \x1bDemo\n---\n# Body\n",
            ),
            (
                "frontmatter-del",
                b"---\nname: demo\ndescription: De\x7fmo\n---\n# Body\n",
            ),
            (
                "frontmatter-u-fffe",
                b"---\nname: demo\ndescription: De\xef\xbf\xbemo\n"
                b"---\n# Body\n",
            ),
        )
        for label, data in rejected:
            with self.subTest(label=label):
                with self.assertRaisesRegex(
                    ValueError, r"^invalid control character in frontmatter$"
                ):
                    project_skill_bytes(data, True, _sha256(data))

        interface_nul = b"interface:\n  display_name: De\x00mo\n"
        with self.subTest(label="ignored-interface-metadata-nul"):
            with self.assertRaisesRegex(
                ValueError,
                r"^invalid control character in metadata source$",
            ):
                read_implicit_policy(interface_nul)

        crlf_body_nul = (
            b"---\r\nname: demo\r\ndescription: Demo\r\nmetadata:\r\n"
            b'  version: "3.2"\r\n---\r\n# Body\x00\r\n'
        )
        expected = (
            b"---\r\nname: demo\r\ndescription: Demo\r\nmetadata:\r\n"
            b'  version: "3.2"\r\n  opencode/autoinvoke: false\r\n'
            b"---\r\n# Body\x00\r\n"
        )
        with self.subTest(label="crlf-body-nul-preserved"):
            projected = project_skill_bytes(
                crlf_body_nul, False, _sha256(crlf_body_nul)
            )
            self.assertEqual(projected, expected)
            self.assertEqual(
                _split_frontmatter(projected)[1],
                _split_frontmatter(crlf_body_nul)[1],
            )
            self.assertIn(b"\x00", _split_frontmatter(projected)[1])


if __name__ == "__main__":
    unittest.main()
