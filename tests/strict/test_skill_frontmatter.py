"""Test-only full YAML gate, separate from the portable description check."""
import json
import unittest
from io import BytesIO
from pathlib import Path

from ruamel.yaml import YAML, YAMLError, __version__

ROOT = Path(__file__).resolve().parents[2]
MAX_BYTES = 64 * 1024


def validate(stream, name):
    # Limit the entire header, including fences, without reading the Markdown body.
    remaining = MAX_BYTES
    lines = []
    while True:
        line = stream.readline(remaining + 1)
        remaining -= len(line)
        if remaining < 0:
            raise ValueError("frontmatter exceeds 64 KiB")
        if not line:
            raise ValueError("missing frontmatter fence")
        text = line.decode("utf-8" if lines else "utf-8-sig")
        fence = text.rstrip("\r\n") == "---"
        if not lines and not fence:
            raise ValueError("missing opening fence")
        if lines and fence:
            break
        lines.append(text)

    yaml = YAML(typ="safe", pure=True)
    yaml.allow_duplicate_keys = False
    data = yaml.load("".join(lines))
    if not isinstance(data, dict):
        raise ValueError("expected a frontmatter mapping")
    if data.get("name") != name:
        raise ValueError(f"name must match directory {name!r}")
    description = data.get("description")
    if not isinstance(description, str) or not 1 <= len(description.strip()) <= 500:
        raise ValueError("expected a description of 1–500 characters")
    return description


class FrontmatterTests(unittest.TestCase):
    def test_parser_version(self):
        self.assertEqual(__version__, "0.18.16")

    def test_repository(self):
        directories = sorted(p for p in (ROOT / "skills").iterdir() if p.is_dir())
        # Coverage follows the exact release manifest, not a frozen skill count.
        version = json.loads((ROOT / "MANIFEST.json").read_text(encoding="utf-8"))["package_version"]
        manifest = json.loads((ROOT / "docs" / "releases" / f"source-manifest-{version}.json").read_text(encoding="utf-8"))
        packaged = {row["path"] for row in manifest["files"]
                    if row["path"].startswith("skills/") and row["path"].count("/") == 2
                    and row["path"].endswith("/SKILL.md")}
        self.assertTrue(packaged, "release contains no canonical skills")
        self.assertEqual(packaged, {(directory / "SKILL.md").relative_to(ROOT).as_posix() for directory in directories})
        for directory in directories:
            path = directory / "SKILL.md"
            with self.subTest(path=path.relative_to(ROOT)), path.open("rb") as stream:
                validate(stream, directory.name)

    def test_valid_scalars(self):
        for scalar in ("'review: package'", '"review: package"', ">-\n  review:\n  package",
                       "|-\n  review: package", "é" * 500):
            with self.subTest(scalar=scalar):
                stream = BytesIO(f"---\nname: demo\ndescription: {scalar}\n---\n".encode())
                self.assertEqual(validate(stream, "demo"), "é" * 500 if scalar.startswith("é") else "review: package")

    def test_invalid_yaml(self):
        for fields in ("description: review: package", "description: ok\nother: a\nother: b",
                       "description: ok\nother: !<broken", "description: ok\nother: !!python/tuple []"):
            with self.subTest(fields=fields), self.assertRaises(YAMLError):
                validate(BytesIO(f"---\nname: demo\n{fields}\n---\n".encode()), "demo")

    def test_invalid_metadata(self):
        for fields in ("", "- item", "name: other\ndescription: ok", "description: ok",
                       "name: demo", "name: demo\ndescription: true", "name: demo\ndescription: ' '",
                       "name: demo\ndescription: " + "a" * 501):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                validate(BytesIO(f"---\n{fields}\n---\n".encode()), "demo")

    def test_fences_and_bound(self):
        for content in (b"", b"name: demo\n---", b"---\nname: demo", b"---\n" + b"x" * MAX_BYTES):
            with self.subTest(size=len(content)), self.assertRaises(ValueError):
                validate(BytesIO(content), "demo")
