#!/usr/bin/env python3
"""Focused unit tests for user-manual-generator (test_env)."""

import base64
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

SKILLS_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "skills", "user-manual-generator")
)
SCRIPTS_DIR = os.path.join(SKILLS_DIR, "scripts")
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

from build_manual import _calc_a4_image_dimensions, run_soffice
from capture_and_annotate import find_optimal_arrow_placement
from annotate_cairo import annotate_image as cairo_annotate_image


class TestEnv(unittest.TestCase):
    def setUp(self):
        self._orig_cwd = os.getcwd()
        self.tmp_dir = tempfile.mkdtemp(prefix="umg_test_")
        os.chdir(self.tmp_dir)
        # Generate a minimal 1x1 PNG for image testing
        self.dummy_png = os.path.join(self.tmp_dir, "test.png")
        png_bytes = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
        )
        with open(self.dummy_png, "wb") as f:
            f.write(png_bytes)

        self.sample_spec = {
            "title": "Test Manual",
            "subtitle": "Automated Test Suite",
            "version": "1.0.0",
            "date": "2026-11-02",
            "language": "en",
            "chapters": [
                {
                    "number": 1,
                    "title": "Introduction",
                    "intro": "Welcome to test manual.",
                    "sections": [
                        {
                            "number": "1.1",
                            "title": "First Section",
                            "body": "This is test body content (See Figure 1.1).",
                            "covers": ["feat1"],
                            "figures": [
                                {
                                    "id": "1.1",
                                    "title": "Sample Screenshot",
                                    "image_path": os.path.relpath(self.dummy_png, os.getcwd()),
                                    "bullets": ["**Step 1**: Click the button."],
                                }
                            ],
                        }
                    ],
                }
            ],
        }
        self.spec_file = os.path.join(self.tmp_dir, "manual_spec.json")
        with open(self.spec_file, "w", encoding="utf-8") as f:
            json.dump(self.sample_spec, f, indent=2)

    def tearDown(self):
        os.chdir(self._orig_cwd)
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_check_env_offline_and_profiles(self):
        """Verify check_env.py passes without errors in offline/no-pip environment."""
        # Default run
        res = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS_DIR, "check_env.py")],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.assertEqual(res.returncode, 0, f"check_env default failed: {res.stderr}")
        self.assertIn("VIABLE FOR CORE WORKFLOW", res.stdout)
        self.assertIn("Word Export (.docx): READY", res.stdout)
        self.assertIn("stdlib-oxml", res.stdout)

        # Markdown profile run
        res_md = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS_DIR, "check_env.py"), "--profile", "markdown"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.assertEqual(res_md.returncode, 0, "check_env --profile markdown failed")

        # Strict profile run fails as expected when Pillow/Playwright are missing
        res_strict = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS_DIR, "check_env.py"), "--strict"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.assertEqual(res_strict.returncode, 1, "check_env --strict should return 1 when optional pkgs missing")

    def test_check_env_liberation_sans_warning_not_failure(self):
        """Verify check_env reports liberation_sans and warns without failing when missing."""
        from unittest import mock
        import check_env

        res = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS_DIR, "check_env.py"), "--json"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.assertEqual(res.returncode, 0, f"check_env --json failed: {res.stderr}")
        payload = json.loads(res.stdout)
        self.assertIn("liberation_sans", payload)

        with mock.patch.object(
            check_env,
            "check_liberation_sans",
            return_value={"available": False, "detail": "WARNING: missing"},
        ):
            info = check_env.inspect_environment()
        self.assertFalse(info["liberation_sans"]["available"])
        self.assertTrue(info["ready_core"])
        report = check_env.format_text_report(info)
        self.assertIn("WARNING - NOT FOUND", report)


if __name__ == "__main__":
    unittest.main()
