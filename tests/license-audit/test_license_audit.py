#!/usr/bin/env python3
"""test_license_audit.py - Unit tests for license-audit scripts.

Tests scan_licenses.py and validate_report.py using Python unittest standard library.
"""

import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

# Add scripts directory to sys.path
SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "skills" / "license-audit" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import scan_licenses
import validate_report


class TestScanLicenses(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.test_path = Path(self.test_dir)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_parse_package_json(self):
        pkg_file = self.test_path / "package.json"
        pkg_file.write_text(
            json.dumps({
                "name": "sample-app",
                "license": "MIT",
                "dependencies": {"express": "^4.19.0"},
                "devDependencies": {"jest": "^29.0.0"},
            }),
            encoding="utf-8",
        )
        res = scan_licenses.parse_package_json(pkg_file)
        self.assertEqual(res["project_name"], "sample-app")
        self.assertEqual(res["project_license"], "MIT")
        self.assertEqual(len(res["components"]), 2)
        scopes = {c["name"]: c["scope"] for c in res["components"]}
        self.assertEqual(scopes["express"], "runtime")
        self.assertEqual(scopes["jest"], "dev")

    def test_parse_package_lock_v2(self):
        lock_file = self.test_path / "package-lock.json"
        lock_file.write_text(
            json.dumps({
                "name": "sample-app",
                "lockfileVersion": 3,
                "packages": {
                    "": {"name": "sample-app", "license": "MIT"},
                    "node_modules/lodash": {
                        "version": "4.17.21",
                        "license": "MIT",
                        "dev": False,
                    },
                    "node_modules/mocha": {
                        "version": "10.2.0",
                        "license": "Apache-2.0",
                        "dev": True,
                    },
                },
            }),
            encoding="utf-8",
        )
        comps = scan_licenses.parse_package_lock(lock_file)
        self.assertEqual(len(comps), 2)
        names = {c["name"]: c for c in comps}
        self.assertIn("lodash", names)
        self.assertEqual(names["lodash"]["license"], "MIT")
        self.assertEqual(names["lodash"]["confidence"], "Declared")
        self.assertEqual(names["lodash"]["scope"], "runtime")
        self.assertEqual(names["mocha"]["scope"], "dev")

    def test_parse_pyproject_pep639(self):
        pyproject = self.test_path / "pyproject.toml"
        pyproject.write_text(
            """
[project]
name = "my-library"
license-expression = "MIT OR Apache-2.0"
classifiers = [
    "Classifier :: License :: OSI Approved :: MIT License",
    "Classifier :: License :: OSI Approved :: Apache Software License",
]
dependencies = [
    "requests>=2.28.0",
    "click>=8.1.0",
]
""",
            encoding="utf-8",
        )
        res = scan_licenses.parse_pyproject_toml(pyproject)
        self.assertEqual(res["project_name"], "my-library")
        self.assertEqual(res["project_license"], "MIT OR Apache-2.0")
        self.assertEqual(len(res["components"]), 2)
        comp_names = [c["name"] for c in res["components"]]
        self.assertIn("requests", comp_names)
        self.assertIn("click", comp_names)

    def test_parse_go_mod_and_requirements_and_malformed_json(self):
        go_mod = self.test_path / "go.mod"
        go_mod.write_text(
            "module example.com/app\n\ngo 1.22\n\nrequire (\n\tgithub.com/gin-gonic/gin v1.9.1\n)\n",
            encoding="utf-8",
        )
        reqs = self.test_path / "requirements.txt"
        reqs.write_text("# comment\nhttpx>=0.27.0\n-r base.txt\n", encoding="utf-8")
        (self.test_path / "package-lock.json").write_text("{not valid json", encoding="utf-8")
        (self.test_path / "icon.svg").write_text("<svg></svg>", encoding="utf-8")

        res = scan_licenses.scan_workspace(self.test_path)
        names = {c["name"] for c in res["components"]}
        self.assertIn("github.com/gin-gonic/gin", names)
        self.assertIn("httpx", names)
        self.assertEqual(len(res["errors"]), 1)
        self.assertTrue(all(c.get("name") is not None for c in res["components"]))
        self.assertTrue(any(a["type"] == "icon" for a in res["assets"]))

    def test_parse_composer_lock(self):
        composer_file = self.test_path / "composer.lock"
        composer_file.write_text(
            json.dumps({
                "packages": [
                    {
                        "name": "monolog/monolog",
                        "version": "3.5.0",
                        "license": ["MIT"],
                    }
                ],
                "packages-dev": [
                    {
                        "name": "phpunit/phpunit",
                        "version": "10.5.0",
                        "license": ["BSD-3-Clause"],
                    }
                ],
            }),
            encoding="utf-8",
        )
        comps = scan_licenses.parse_composer_lock(composer_file)
        self.assertEqual(len(comps), 2)
        names = {c["name"]: c for c in comps}
        self.assertEqual(names["monolog/monolog"]["license"], "MIT")
        self.assertEqual(names["monolog/monolog"]["scope"], "runtime")
        self.assertEqual(names["phpunit/phpunit"]["license"], "BSD-3-Clause")
        self.assertEqual(names["phpunit/phpunit"]["scope"], "dev")

    def test_scan_workspace_assets_and_licenses(self):
        # Create a mock font file
        fonts_dir = self.test_path / "public" / "fonts"
        fonts_dir.mkdir(parents=True)
        (fonts_dir / "inter.woff2").write_bytes(b"\x00\x01\x00\x00")

        # Create a mock root license file
        (self.test_path / "LICENSE").write_text("MIT License...", encoding="utf-8")

        res = scan_licenses.scan_workspace(self.test_path)
        self.assertEqual(res["assets_count"], 1)
        self.assertEqual(res["assets"][0]["format"], "woff2")
        self.assertEqual(len(res["license_files"]), 1)
        self.assertEqual(res["license_files"][0]["filename"], "LICENSE")

    def test_scan_vendor_and_third_party_licenses_and_go_modules(self):
        # Vendored Go module + license with SPDX tag + long prose
        vendor_pkg = self.test_path / "vendor" / "github.com" / "example" / "lib"
        vendor_pkg.mkdir(parents=True)
        long_prose = "MIT License\n" + ("Permission is hereby granted. " * 200)
        (vendor_pkg / "LICENSE").write_text(
            f"// SPDX-License-Identifier: MIT\n{long_prose}",
            encoding="utf-8",
        )
        (vendor_pkg / "COPYING.txt").write_text("Apache License 2.0\nDetails...", encoding="utf-8")

        modules_txt = self.test_path / "vendor" / "modules.txt"
        modules_txt.write_text(
            "# github.com/gin-gonic/gin v1.9.1\n"
            "## explicit; go 1.18\n"
            "github.com/gin-gonic/gin\n"
            "# golang.org/x/sys v0.15.0 => ../local-sys\n"
            "## explicit; go 1.17\n"
            "golang.org/x/sys/unix\n",
            encoding="utf-8",
        )

        # third_party NOTICE file
        tp_dir = self.test_path / "third_party" / "acme"
        tp_dir.mkdir(parents=True)
        (tp_dir / "NOTICE").write_text("SPDX-License-Identifier: BSD-3-Clause\nAcme Corp.\n", encoding="utf-8")

        res = scan_licenses.scan_workspace(self.test_path)

        # vendor/ must NOT be skipped
        self.assertNotIn("vendor", res["skipped_directories"])
        self.assertIn("vendor/modules.txt", res["manifests_detected"])

        # Go vendor modules parsed
        go_comps = {c["name"]: c for c in res["components"] if c["ecosystem"] == "go"}
        self.assertIn("github.com/gin-gonic/gin", go_comps)
        self.assertEqual(go_comps["github.com/gin-gonic/gin"]["version"], "v1.9.1")
        self.assertIn("golang.org/x/sys", go_comps)
        self.assertEqual(go_comps["golang.org/x/sys"]["version"], "v0.15.0")

        # Vendored LICENSE/COPYING/NOTICE files extracted with bounded headers
        lic_by_path = {entry["path"]: entry for entry in res["license_files"]}
        vendor_lic = lic_by_path["vendor/github.com/example/lib/LICENSE"]
        self.assertTrue(vendor_lic.get("vendored"))
        self.assertEqual(vendor_lic.get("spdx_identifier"), "MIT")
        self.assertLessEqual(len(vendor_lic.get("header", "")), 120)
        self.assertIn("vendor/github.com/example/lib/COPYING.txt", lic_by_path)
        tp_notice = lic_by_path["third_party/acme/NOTICE"]
        self.assertTrue(tp_notice.get("vendored"))
        self.assertEqual(tp_notice.get("spdx_identifier"), "BSD-3-Clause")

    def test_skipped_directories_disclosure_json_and_summary(self):
        (self.test_path / "node_modules" / "left-pad").mkdir(parents=True)
        (self.test_path / "node_modules" / "left-pad" / "LICENSE").write_text("WTFPL", encoding="utf-8")
        (self.test_path / ".venv" / "lib").mkdir(parents=True)
        (self.test_path / "target" / "debug").mkdir(parents=True)
        (self.test_path / "vendor" / "pkg").mkdir(parents=True)
        (self.test_path / "vendor" / "pkg" / "LICENSE").write_text("MIT License", encoding="utf-8")

        res = scan_licenses.scan_workspace(self.test_path)
        self.assertEqual(res["skipped_directories"], [".venv", "node_modules", "target"])

        # Summary CLI output discloses skipped directories
        orig_argv = sys.argv
        buf = io.StringIO()
        try:
            sys.argv = ["scan_licenses.py", str(self.test_path), "--format", "summary"]
            with redirect_stdout(buf):
                scan_licenses.main()
        finally:
            sys.argv = orig_argv
        output = buf.getvalue()
        self.assertIn("Skipped directories (3): .venv, node_modules, target", output)


class TestValidateReport(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.test_path = Path(self.test_dir)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_validate_valid_report(self):
        report_file = self.test_path / "LICENSE-AUDIT.md"
        report_file.write_text(
            """# License Audit Report

## Summary
Ready to ship. 0 blockers.

## Context and assumptions
Closed source SaaS.

## Coverage
Inspected npm lockfile.

## Inventory
| Component | Version | Type | Scope | License (SPDX) | Confidence | Evidence |
|---|---|---|---|---|---|---|
| express | 4.19.2 | npm | runtime | MIT | Verified | package-lock.json |

## Findings
| # | Severity | Component | Issue | Why It Matters in This Context |
|---|---|---|---|---|
| 1 | Low | express | None | Permissive |

## Obligations
Retain MIT notice.

## Recommendations
No action needed.

## Unverified and limitations
None. Not legal advice.
""",
            encoding="utf-8",
        )
        is_valid, errors, warnings = validate_report.validate_report(report_file)
        self.assertTrue(is_valid, f"Errors: {errors}")
        self.assertEqual(len(errors), 0)

    def test_validate_missing_section(self):
        report_file = self.test_path / "LICENSE-AUDIT.md"
        report_file.write_text(
            """# License Audit Report

## Summary
Ready to ship.

## Inventory
| Component | Version | Type | Scope | License (SPDX) | Confidence | Evidence |
|---|---|---|---|---|---|---|
| express | 4.19.2 | npm | runtime | MIT | Verified | package-lock.json |
""",
            encoding="utf-8",
        )
        is_valid, errors, warnings = validate_report.validate_report(report_file)
        self.assertFalse(is_valid)
        self.assertTrue(any("Findings" in e for e in errors))

    def test_validate_invalid_confidence(self):
        report_file = self.test_path / "LICENSE-AUDIT.md"
        report_file.write_text(
            """# License Audit Report

## Summary
Check confidence.

## Context and assumptions
Internal.

## Coverage
npm.

## Inventory
| Component | Version | Type | Scope | License (SPDX) | Confidence | Evidence |
|---|---|---|---|---|---|---|
| my-pkg | 1.0.0 | npm | runtime | MIT | Guessed | package.json |

## Findings
| # | Severity | Component | Issue | Why It Matters in This Context |
|---|---|---|---|---|
| 1 | Low | my-pkg | None | None |

## Obligations
None.

## Recommendations
None.

## Unverified and limitations
None.
""",
            encoding="utf-8",
        )
        is_valid, errors, warnings = validate_report.validate_report(report_file)
        self.assertFalse(is_valid)
        self.assertTrue(any("Invalid confidence" in e for e in errors))

    def test_validate_invalid_severity(self):
        report_file = self.test_path / "LICENSE-AUDIT.md"
        report_file.write_text(
            """# License Audit Report

## Summary
Check severity.

## Context and assumptions
Internal.

## Coverage
npm.

## Inventory
| Component | Version | Type | Scope | License (SPDX) | Confidence | Evidence |
|---|---|---|---|---|---|---|
| my-pkg | 1.0.0 | npm | runtime | MIT | Verified | package.json |

## Findings
| # | Severity | Component | Issue | Why It Matters in This Context |
|---|---|---|---|---|
| 1 | Catastrophic | my-pkg | Critical error | Urgent |

## Obligations
None.

## Recommendations
None.

## Unverified and limitations
None.
""",
            encoding="utf-8",
        )
        is_valid, errors, warnings = validate_report.validate_report(report_file)
        self.assertFalse(is_valid)
        self.assertTrue(any("Invalid severity" in e for e in errors))

    def test_validate_rejects_unfilled_template(self):
        tpl = Path(__file__).resolve().parents[2] / "skills" / "license-audit" / "assets" / "report-template.md"
        is_valid, errors, _ = validate_report.validate_report(tpl)
        self.assertFalse(is_valid)
        self.assertTrue(any("placeholder" in e.lower() for e in errors), errors)


if __name__ == "__main__":
    unittest.main()

