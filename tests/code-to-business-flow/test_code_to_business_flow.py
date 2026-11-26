"""Unit tests for the code-to-business-flow skill scripts."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "skills" / "code-to-business-flow" / "scripts"

VALID_REPORT = """# Business Flow Report

## Summary

Overview of the sample app.

```mermaid
flowchart LR
    A[User] --> B[Submit Order]
```

## Flows

### Submit Order

1. User submits an order.

```mermaid
flowchart TD
    Start[Start] --> Save[Save Order]
```

| Rule ID | Rule | Tag | Evidence |
|---|---|---|---|
| BR-1 | Order requires positive total. | [FACT] | `app.py:2` |
| BR-2 | Confirmation email is queued? | [UNKNOWN] | Pending confirmation |

## Technical Detail

Coverage and notes.
"""


def run_script(script_name: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / script_name), *args],
        capture_output=True,
        text=True,
        check=False,
    )


class TestCodeToBusinessFlow(unittest.TestCase):
    def test_scripts_help_exit_zero(self) -> None:
        for script in ("scan_repo.py", "validate_report.py", "render_report.py"):
            with self.subTest(script=script):
                res = run_script(script, "--help")
                self.assertEqual(res.returncode, 0, res.stderr)

    def test_scan_repo_writes_valid_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app.py").write_text(
                "def create_order(total):\n    if total <= 0:\n        raise ValueError('bad')\n",
                encoding="utf-8",
            )
            out_json = root / "scan.json"
            res = run_script("scan_repo.py", str(root), "--output", str(out_json))
            self.assertEqual(res.returncode, 0, res.stderr)
            data = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertIsInstance(data, dict)

    def test_validate_report_valid(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app.py").write_text(
                "def create_order(total):\n    assert total > 0\n",
                encoding="utf-8",
            )
            report = root / "report.md"
            report.write_text(VALID_REPORT, encoding="utf-8")

            res = run_script("validate_report.py", str(report), "--root", str(root))
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            payload = json.loads(res.stdout)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["errors"], [])

    def test_validate_report_rejects_fact_without_ref_and_root_escape(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            root.mkdir()
            (root / "app.py").write_text("x = 1\n", encoding="utf-8")
            (Path(tmp) / "secret.py").write_text("secret = 1\n", encoding="utf-8")

            bad_report = VALID_REPORT.replace(
                "| BR-1 | Order requires positive total. | [FACT] | `app.py:2` |",
                "| BR-1 | Order requires positive total. | [FACT] | missing ref |\n"
                "| BR-3 | Reads external file. | [FACT] | `../secret.py:1` |",
            )
            report = root / "report.md"
            report.write_text(bad_report, encoding="utf-8")

            res = run_script("validate_report.py", str(report), "--root", str(root))
            self.assertEqual(res.returncode, 1)
            payload = json.loads(res.stdout)
            self.assertFalse(payload["ok"])
            messages = " ".join(err["message"] for err in payload["errors"])
            self.assertIn("[FACT] without a `path:line` reference", messages)
            self.assertIn("escapes the repo root", messages)

    def test_render_report_tabs_badges_mermaid_and_xss_escaping(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            xss_report = VALID_REPORT.replace(
                "Overview of the sample app.",
                "Overview <script>alert('xss')</script> of the sample app.",
            )
            report = root / "report.md"
            out_html = root / "report.html"
            report.write_text(xss_report, encoding="utf-8")

            res = run_script("render_report.py", str(report), "--output", str(out_html))
            self.assertEqual(res.returncode, 0, res.stderr)
            html_out = out_html.read_text(encoding="utf-8")
            self.assertIn('role="tab"', html_out)
            self.assertIn('class="badge fact"', html_out)
            self.assertIn('class="mermaid"', html_out)
            self.assertNotIn("<script>alert('xss')</script>", html_out)
            self.assertIn("&lt;script&gt;alert(&#x27;xss&#x27;)&lt;/script&gt;", html_out)


if __name__ == "__main__":
    unittest.main()
