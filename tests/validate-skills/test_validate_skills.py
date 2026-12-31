#!/usr/bin/env python3
"""Unit tests for scripts/validate_skills.py."""

from __future__ import annotations

import builtins
import importlib.util
import io
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from typing import List
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "validate_skills.py"
spec = importlib.util.spec_from_file_location("validate_skills", SCRIPT)
vs = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(vs)


def _create_min_repo(
    root: Path,
    name: str = "demo-skill",
    version: str = "0.1.0",
    readme_version: str = "0.1.0",
    description: str = "Short focused description for demo skill triggering.",
    compatibility: str = "Python 3.8+ stdlib.",
    body: str = "Run `scripts/run.py`.\n",
) -> Path:
    sdir = root / "skills" / name
    (sdir / "scripts").mkdir(parents=True)
    (sdir / "scripts" / "run.py").write_text("print('ok')\n", encoding="utf-8")
    (sdir / "SKILL.md").write_text(
        f"---\n"
        f"name: {name}\n"
        f"description: {description}\n"
        f"license: MIT\n"
        f"compatibility: {compatibility}\n"
        f"metadata:\n"
        f'  version: "{version}"\n'
        f"---\n\n# Demo\n\n{body}",
        encoding="utf-8",
    )
    (root / "docs").mkdir(parents=True, exist_ok=True)
    (root / "docs" / f"{name}.md").write_text("# Demo Guide\n", encoding="utf-8")
    (root / "tests" / name).mkdir(parents=True, exist_ok=True)
    (root / "tests" / name / "test_demo.py").write_text("", encoding="utf-8")
    (root / "README.md").write_text(
        f"| [`{name}`](skills/{name}/SKILL.md) | `{readme_version}` | Py | Desc | [Guide](docs/{name}.md) |\n"
        f"npx skills add sepsarip/agent-skills --skill {name}\n",
        encoding="utf-8",
    )
    return sdir


class TestValidateSkills(unittest.TestCase):
    def test_strip_yaml_scalar_escaped_quotes(self) -> None:
        self.assertEqual(vs.strip_yaml_scalar('"foo \\"bar\\" baz"'), 'foo "bar" baz')
        self.assertEqual(vs.strip_yaml_scalar("'it''s ok'"), "it's ok")

    def test_extract_yaml_scalar_multiline_flow(self) -> None:
        lines = ["description: First line", "  second line", "  third line", "license: MIT"]
        self.assertEqual(vs.extract_yaml_scalar(lines, "description"), "First line second line third line")

    def test_valid_repo_passes_strict(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            _create_min_repo(root)
            self.assertEqual(vs.validate_repo(root, strict=True), 0)

    def test_readme_version_mismatch_fails(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            _create_min_repo(root, version="0.2.0", readme_version="0.1.0")
            self.assertEqual(vs.validate_repo(root), 1)

    def test_skill_tests_directory_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            sdir = _create_min_repo(root)
            (sdir / "tests").mkdir()
            self.assertEqual(vs.validate_repo(root), 1)

    def test_description_budget_warn_and_error(self) -> None:
        warn_desc = "token " * 110
        warn_tokens = vs.count_tokens(warn_desc.strip())
        self.assertGreater(warn_tokens, vs.WARN_DESC_TOKENS)
        self.assertLessEqual(warn_tokens, vs.ERROR_DESC_TOKENS)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            _create_min_repo(root, description=warn_desc.strip())
            self.assertEqual(vs.validate_repo(root, strict=False), 0)
            self.assertEqual(vs.validate_repo(root, strict=True), 1)

        err_desc = "x " * 210
        self.assertLessEqual(len(err_desc.strip()), vs.MAX_DESC_LEN)
        self.assertGreater(vs.count_tokens(err_desc.strip()), vs.ERROR_DESC_TOKENS)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            _create_min_repo(root, description=err_desc.strip())
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                rc = vs.validate_repo(root, strict=False)
            self.assertEqual(rc, 1)
            self.assertIn("exceeds Level 1 ceiling", stderr.getvalue())

        long_chars = "a" * 1025
        self.assertLessEqual(vs.count_tokens(long_chars), vs.ERROR_DESC_TOKENS)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            _create_min_repo(root, description=long_chars)
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                rc = vs.validate_repo(root, strict=False)
            self.assertEqual(rc, 1)
            self.assertIn("exceeds 1024 chars", stderr.getvalue())

    def test_count_tokens_handles_special_tokens(self) -> None:
        self.assertGreater(vs.count_tokens("hello <|endoftext|> world"), 0)

    def test_missing_tiktoken_fails_fast(self) -> None:
        real_import = builtins.__import__

        def fake_import(name, globals=None, locals=None, fromlist=(), level=0):
            if name == "tiktoken":
                raise ImportError("No module named 'tiktoken'")
            return real_import(name, globals, locals, fromlist, level)

        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            _create_min_repo(root)
            stderr = io.StringIO()
            vs._get_encoding.cache_clear()
            try:
                with mock.patch("builtins.__import__", side_effect=fake_import):
                    with redirect_stderr(stderr):
                        rc = vs.validate_repo(root)
            finally:
                vs._get_encoding.cache_clear()
            self.assertEqual(rc, 1)
            self.assertIn("tiktoken is required", stderr.getvalue())

    def test_compatibility_max_len_fails(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            _create_min_repo(root, compatibility="x" * 501)
            self.assertEqual(vs.validate_repo(root), 1)

    def test_broken_bundled_reference_fails(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            _create_min_repo(root, body="Run `scripts/missing.py`.\n")
            errors: List[str] = []
            vs.validate_skill_file(root / "skills" / "demo-skill", errors)
            self.assertTrue(any("scripts/missing.py" in e for e in errors), errors)

    def test_issue_template_missing_skill_fails(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            _create_min_repo(root)
            tdir = root / ".github" / "ISSUE_TEMPLATE"
            tdir.mkdir(parents=True)
            (tdir / "bug_report.yml").write_text(
                "options:\n  - demo-skill\n  - Other\n", encoding="utf-8"
            )
            (tdir / "feature_request.yml").write_text(
                "options:\n  - demo-skill\n  - Other\n", encoding="utf-8"
            )
            self.assertEqual(vs.validate_repo(root, strict=True), 0)

            (tdir / "feature_request.yml").write_text(
                "options:\n  - Other\n", encoding="utf-8"
            )
            self.assertEqual(vs.validate_repo(root, strict=True), 1)


if __name__ == "__main__":
    unittest.main()
