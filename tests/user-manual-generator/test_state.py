#!/usr/bin/env python3
"""Focused unit tests for user-manual-generator (test_state)."""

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


class TestState(unittest.TestCase):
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

    def test_coverage_with_json_array(self):
        """Verify manual_state.py coverage handles top-level array [...] without 'list' has no attribute 'get'."""
        array_inv = [
            {"id": "feat1", "name": "Feature 1", "route": "/feat1"},
            {"id": "feat2", "name": "Feature 2", "route": "/feat2"},
        ]
        inv_file = os.path.join(self.tmp_dir, "inventory_array.json")
        with open(inv_file, "w", encoding="utf-8") as f:
            json.dump(array_inv, f)

        cmd = [
            sys.executable,
            os.path.join(SCRIPTS_DIR, "manual_state.py"),
            "coverage",
            "--spec",
            self.spec_file,
            "--inventory",
            inv_file,
            "--json",
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(res.returncode, 0, f"coverage failed: {res.stderr}")
        data = json.loads(res.stdout)
        self.assertEqual(data["total_inventory_features"], 2)
        self.assertEqual(data["covered_count"], 1)
        self.assertEqual(data["missing_count"], 1)

    def test_coverage_with_dict_and_string_items(self):
        """Verify manual_state.py coverage handles object format and list of strings."""
        dict_inv = {"features": ["feat1", "feat_string_only"]}
        inv_file = os.path.join(self.tmp_dir, "inventory_strings.json")
        with open(inv_file, "w", encoding="utf-8") as f:
            json.dump(dict_inv, f)

        cmd = [
            sys.executable,
            os.path.join(SCRIPTS_DIR, "manual_state.py"),
            "coverage",
            "--spec",
            self.spec_file,
            "--inventory",
            inv_file,
            "--json",
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(res.returncode, 0, f"coverage failed: {res.stderr}")
        data = json.loads(res.stdout)
        self.assertEqual(data["total_inventory_features"], 2)
        self.assertEqual(data["covered_count"], 1)
        self.assertEqual(data["missing_count"], 1)

    def test_default_out_dir_manual_state(self):
        """Verify manual_state.py status parser defaults --out-dir to docs/manual_book."""
        from manual_state import build_parser
        parser = build_parser()
        args = parser.parse_args(["status", "--spec", self.spec_file])
        self.assertEqual(args.out_dir, "docs/manual_book")

    def test_default_paths_manual_state_parser(self):
        """Verify manual_state.py subcommands default to docs/manual_book paths."""
        from manual_state import build_parser
        parser = build_parser()

        # status defaults
        s_args = parser.parse_args(["status"])
        self.assertEqual(s_args.spec, "docs/manual_book/manual_spec.json")
        self.assertEqual(s_args.out_dir, "docs/manual_book")

        # mark defaults
        m_args = parser.parse_args(["mark", "--phase", "outline-approved"])
        self.assertEqual(m_args.progress, "docs/manual_book/manual_progress.json")

        # coverage defaults
        c_args = parser.parse_args(["coverage"])
        self.assertEqual(c_args.spec, "docs/manual_book/manual_spec.json")
        self.assertEqual(c_args.inventory, "docs/manual_book/feature_inventory.json")
        self.assertEqual(c_args.report, "docs/manual_book/manual_gap_report.md")

        # import-md defaults
        i_args = parser.parse_args(["import-md", "--input", "test.md"])
        self.assertEqual(i_args.spec_out, "docs/manual_book/manual_spec.json")

        # renumber defaults
        r_args = parser.parse_args(["renumber"])
        self.assertEqual(r_args.spec, "docs/manual_book/manual_spec.json")

    def test_import_md_roundtrip_from_build_manual(self):
        """Verify manual_state.py import-md cleanly round-trips Markdown generated by build_manual.py."""
        out_dir = os.path.join(self.tmp_dir, "roundtrip_out")
        cmd_build = [
            sys.executable,
            os.path.join(SCRIPTS_DIR, "build_manual.py"),
            "--spec",
            self.spec_file,
            "--out-dir",
            out_dir,
            "--basename",
            "RoundtripManual",
            "--format",
            "md",
        ]
        res_b = subprocess.run(cmd_build, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(res_b.returncode, 0, f"build failed: {res_b.stderr}")

        md_path = os.path.join(out_dir, "RoundtripManual.md")
        reimported_spec_path = os.path.join(self.tmp_dir, "reimported_spec.json")
        cmd_imp = [
            sys.executable,
            os.path.join(SCRIPTS_DIR, "manual_state.py"),
            "import-md",
            "--input",
            md_path,
            "--spec-out",
            reimported_spec_path,
        ]
        res_i = subprocess.run(cmd_imp, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(res_i.returncode, 0, f"import-md failed: {res_i.stderr}")

        with open(reimported_spec_path, "r", encoding="utf-8") as f:
            imported = json.load(f)

        self.assertEqual(imported["title"], "Test Manual")
        self.assertEqual(imported["subtitle"], "Automated Test Suite")
        self.assertEqual(imported["version"], "1.0.0")
        self.assertEqual(len(imported["chapters"]), 1)
        ch = imported["chapters"][0]
        self.assertEqual(ch["title"], "Introduction")
        self.assertEqual(len(ch["sections"]), 1)
        sec = ch["sections"][0]
        self.assertEqual(sec["title"], "First Section")
        self.assertNotIn("<div", sec["body"])
        self.assertNotIn("<style>", sec["body"])
        self.assertEqual(len(sec["figures"]), 1)
        fig = sec["figures"][0]
        self.assertEqual(fig["id"], "1.1")
        self.assertEqual(fig["title"], "Sample Screenshot")
        self.assertTrue(fig["image_path"].endswith("test.png"))
        self.assertEqual(fig["bullets"], ["**Step 1**: Click the button."])

    def test_import_md_legacy_and_new_caption_formats(self):
        """Verify import-md parses both bold-label/regular-title captions and legacy <em><b> captions."""
        md_sample = os.path.join(self.tmp_dir, "mixed_captions.md")
        with open(md_sample, "w", encoding="utf-8") as f:
            f.write(
                "# Mixed Manual\n\n"
                "## Chapter 1: Guide\n\n"
                "### 1.1 Screens\n\n"
                "Intro (See Figure 1.1) and (See Figure 1.2).\n\n"
                '<div align="center"><p><b>Figure 1.1:</b> New Format Caption</p></div>\n\n'
                '<div align="center">\n'
                '  <img src="assets/final/a.png" alt="Figure 1.2: Legacy Format Caption" /><br/>\n'
                "  <p><em><b>Figure 1.2: Legacy Format Caption</b></em></p>\n"
                "</div>\n"
            )
        out_spec = os.path.join(self.tmp_dir, "mixed_spec.json")
        res = subprocess.run(
            [
                sys.executable,
                os.path.join(SCRIPTS_DIR, "manual_state.py"),
                "import-md",
                "--input",
                md_sample,
                "--spec-out",
                out_spec,
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.assertEqual(res.returncode, 0, f"import-md failed: {res.stderr}")
        with open(out_spec, "r", encoding="utf-8") as f:
            data = json.load(f)
        figs = data["chapters"][0]["sections"][0]["figures"]
        self.assertEqual(len(figs), 2)
        self.assertEqual(figs[0]["id"], "1.1")
        self.assertEqual(figs[0]["title"], "New Format Caption")
        self.assertEqual(figs[1]["id"], "1.2")
        self.assertEqual(figs[1]["title"], "Legacy Format Caption")

    def test_manual_state_portable_paths_and_collision_gate(self):
        """Verify manual_state resolves portable paths in custom folder and blocks mark --verified on collisions."""
        custom_dir = os.path.join(self.tmp_dir, "custom_manual")
        os.makedirs(os.path.join(custom_dir, "assets", "raw"), exist_ok=True)
        os.makedirs(os.path.join(custom_dir, "assets", "final"), exist_ok=True)
        raw_p = os.path.join(custom_dir, "assets", "raw", "1_1.png")
        fin_p = os.path.join(custom_dir, "assets", "final", "1_1.png")
        shutil.copy2(self.dummy_png, raw_p)
        shutil.copy2(self.dummy_png, fin_p)

        # Spec uses legacy 'docs/manual_book/assets/...' path inside relocated 'custom_manual/' directory
        spec_obj = json.loads(json.dumps(self.sample_spec))
        spec_obj["chapters"][0]["sections"][0]["figures"][0]["image_path"] = "docs/manual_book/assets/final/1_1.png"
        spec_obj["chapters"][0]["sections"][0]["figures"][0]["source"] = {
            "raw": "docs/manual_book/assets/raw/1_1.png"
        }
        spec_p = os.path.join(custom_dir, "manual_spec.json")
        with open(spec_p, "w", encoding="utf-8") as f:
            json.dump(spec_obj, f)

        # 1. Status should find both raw and final images via portable fallback (0 missing)
        res_st = subprocess.run(
            [
                sys.executable,
                os.path.join(SCRIPTS_DIR, "manual_state.py"),
                "status",
                "--spec",
                spec_p,
                "--out-dir",
                custom_dir,
                "--json",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.assertEqual(res_st.returncode, 0, res_st.stderr)
        st_data = json.loads(res_st.stdout)
        self.assertEqual(st_data["missing_raw"], 0)
        self.assertEqual(st_data["missing_annotated"], 0)

        # 2. Write an audit sidecar with unresolved_collisions=1 and verify mark --verified rejects it
        audit_p = os.path.join(custom_dir, "assets", "final", "1_1.arrows.json")
        with open(audit_p, "w", encoding="utf-8") as f:
            json.dump({"unresolved_collisions": 1, "arrows": []}, f)

        prog_p = os.path.join(custom_dir, "manual_progress.json")
        res_bad = subprocess.run(
            [
                sys.executable,
                os.path.join(SCRIPTS_DIR, "manual_state.py"),
                "mark",
                "--progress",
                prog_p,
                "--figure",
                "1.1",
                "--verified",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.assertNotEqual(res_bad.returncode, 0, "mark --verified should fail when unresolved_collisions > 0")
        self.assertIn("unresolved", res_bad.stderr.lower())

    def test_mark_multiple_figures_verified(self):
        """Verify manual_state.py mark accepts comma-separated --figure IDs in one call."""
        docs_dir = os.path.join(self.tmp_dir, "multi_mark")
        fin_dir = os.path.join(docs_dir, "assets", "final")
        os.makedirs(fin_dir, exist_ok=True)
        for name in ("a", "b"):
            shutil.copy2(self.dummy_png, os.path.join(fin_dir, f"{name}.png"))
            with open(os.path.join(fin_dir, f"{name}.arrows.json"), "w", encoding="utf-8") as f:
                json.dump({"unresolved_collisions": 0, "arrows": []}, f)

        spec_obj = json.loads(json.dumps(self.sample_spec))
        spec_obj["chapters"][0]["sections"][0]["figures"] = [
            {"id": "1.1", "title": "A", "image_path": "assets/final/a.png", "bullets": []},
            {"id": "1.2", "title": "B", "image_path": "assets/final/b.png", "bullets": []},
        ]
        spec_p = os.path.join(docs_dir, "manual_spec.json")
        prog_p = os.path.join(docs_dir, "manual_progress.json")
        with open(spec_p, "w", encoding="utf-8") as f:
            json.dump(spec_obj, f)

        res = subprocess.run(
            [
                sys.executable,
                os.path.join(SCRIPTS_DIR, "manual_state.py"),
                "mark",
                "--progress",
                prog_p,
                "--spec",
                spec_p,
                "--figure",
                "1.1,1.2",
                "--verified",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.assertEqual(res.returncode, 0, f"multi-figure mark failed: {res.stderr}")
        with open(prog_p, "r", encoding="utf-8") as f:
            prog = json.load(f)
        self.assertTrue(prog["figures"]["1.1"]["verified"])
        self.assertTrue(prog["figures"]["1.2"]["verified"])

    def test_corrupt_arrows_json_blocks_mark_verified(self):
        """Verify corrupt .arrows.json sidecar rejects mark --verified instead of bypassing gate."""
        audit_p = f"{os.path.splitext(self.dummy_png)[0]}.arrows.json"
        with open(audit_p, "w", encoding="utf-8") as f:
            f.write("{corrupt json")
        prog_p = os.path.join(self.tmp_dir, "manual_progress.json")
        res = subprocess.run(
            [
                sys.executable,
                os.path.join(SCRIPTS_DIR, "manual_state.py"),
                "mark",
                "--progress",
                prog_p,
                "--spec",
                self.spec_file,
                "--figure",
                "1.1",
                "--verified",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("corrupt", res.stderr.lower())


    def test_validate_workspace_path_is_pure(self):
        """Verify validate_workspace_path does not create parent directories as a side effect."""
        from _umg.paths import validate_workspace_path
        nested = os.path.join(self.tmp_dir, "nonexistent_dir", "out.png")
        resolved = validate_workspace_path(nested, must_exist=False)
        self.assertEqual(resolved, os.path.realpath(nested))
        self.assertFalse(os.path.exists(os.path.dirname(nested)))

    def test_outline_docx_rejects_oversized_document_xml(self):
        """Verify cmd_outline_docx rejects word/document.xml exceeding 20 MB uncompressed."""
        import argparse
        import zipfile
        from manual_state import cmd_outline_docx

        docx_path = os.path.join(self.tmp_dir, "oversized.docx")
        with zipfile.ZipFile(docx_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("word/document.xml", b" " * 20_000_001)

        with self.assertRaises(ValueError) as ctx:
            cmd_outline_docx(argparse.Namespace(input=docx_path))
        self.assertIn("20MB", str(ctx.exception))

if __name__ == "__main__":
    unittest.main()
