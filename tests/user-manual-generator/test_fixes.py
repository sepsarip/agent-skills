#!/usr/bin/env python3
"""
Comprehensive automated test suite verifying fixes for:
1. A4 image scaling bounds & center alignment for both image and caption.
2. Compact arrow placement, guide grid snapping, and local anti-collision nudging.
3. Offline and no-pip environment resilience in check_env.py.
4. Stdlib OpenXML DOCX generation & Markdown-only modes without external dependencies.
5. Flexible schema validation in manual_state.py coverage (arrays, dicts, strings).
"""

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
sys.path.insert(0, SCRIPTS_DIR)

from build_manual import _calc_a4_image_dimensions, run_soffice
from capture_and_annotate import find_optimal_arrow_placement
from embed_images import embed_images_in_docx
from annotate_cairo import annotate_image as cairo_annotate_image


class TestUserManualGeneratorFixes(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix=".test_tmp_", dir=os.getcwd())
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
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    # -------------------------------------------------------------
    # 1. Issue 5: Robust Inventory Schema in manual_state.py coverage
    # -------------------------------------------------------------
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

    # -------------------------------------------------------------
    # 2. Issue 1: A4 Paper Boundaries & Align Center (Image + Caption)
    # -------------------------------------------------------------
    def test_a4_image_dimensions_bounds(self):
        """Verify _calc_a4_image_dimensions keeps images strictly within A4 limits."""
        # Create a tall dummy PNG header: 1000px wide x 2500px tall
        tall_png = os.path.join(self.tmp_dir, "tall.png")
        # Minimal PNG header with 1000x2500 resolution
        import struct
        png_head = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + struct.pack(">II", 1000, 2500) + b"\x08\x02\x00\x00\x00"
        with open(tall_png, "wb") as f:
            f.write(png_head + b"\x00" * 64)

        w, h = _calc_a4_image_dimensions(tall_png, max_w=5.8, max_h=5.2)
        self.assertLessEqual(w, 5.8)
        self.assertLessEqual(h, 5.2)
        # For tall 1000x2500 (aspect 0.4), height should hit max 5.2 and width should be ~2.08
        self.assertAlmostEqual(h, 5.2, places=1)
        self.assertAlmostEqual(w, 5.2 * 0.4, places=1)

    def test_build_markdown_centers_image_and_caption(self):
        """Verify build_manual.py centers both image and caption in Markdown."""
        out_dir = os.path.join(self.tmp_dir, "out_md")
        cmd = [
            sys.executable,
            os.path.join(SCRIPTS_DIR, "build_manual.py"),
            "--spec",
            self.spec_file,
            "--out-dir",
            out_dir,
            "--basename",
            "Centered_Manual",
            "--format",
            "md",
            "--verify",
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(res.returncode, 0, f"build_manual failed: {res.stderr}")

        md_path = os.path.join(out_dir, "Centered_Manual.md")
        self.assertTrue(os.path.exists(md_path))
        with open(md_path, "r", encoding="utf-8") as f:
            md_content = f.read()

        # Check for centered image and caption div
        self.assertIn('<div align="center">', md_content)
        self.assertIn("<img src=", md_content)
        self.assertIn("<p><b>Figure 1.1:</b> Sample Screenshot</p>", md_content)

    # -------------------------------------------------------------
    # 3. Stdlib OpenXML DOCX & Markdown-Only Modes
    # -------------------------------------------------------------
    def test_build_manual_format_md_without_docx(self):
        """Verify --format md builds cleanly without writing a DOCX output."""
        out_dir = os.path.join(self.tmp_dir, "out_md_only")
        cmd = [
            sys.executable,
            os.path.join(SCRIPTS_DIR, "build_manual.py"),
            "--spec",
            self.spec_file,
            "--out-dir",
            out_dir,
            "--basename",
            "MarkdownOnly",
            "--format",
            "md",
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(res.returncode, 0, f"Markdown build failed: {res.stderr}")
        self.assertTrue(os.path.exists(os.path.join(out_dir, "MarkdownOnly.md")))
        self.assertFalse(os.path.exists(os.path.join(out_dir, "MarkdownOnly.docx")))

    def test_build_manual_all_format_with_libreoffice_fallback(self):
        """Verify --format all produces both MD and stdlib OpenXML DOCX with valid bookmarks and hyperlinks."""
        out_dir = os.path.join(self.tmp_dir, "out_all")
        cmd = [
            sys.executable,
            os.path.join(SCRIPTS_DIR, "build_manual.py"),
            "--spec",
            self.spec_file,
            "--out-dir",
            out_dir,
            "--basename",
            "FullManual",
            "--format",
            "all",
            "--verify",
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(res.returncode, 0, f"Full build failed: {res.stderr}")
        md_file = os.path.join(out_dir, "FullManual.md")
        docx_file = os.path.join(out_dir, "FullManual.docx")
        self.assertTrue(os.path.exists(md_file), "Markdown output missing")
        self.assertTrue(os.path.exists(docx_file), "DOCX output missing from LibreOffice fallback")

        # Verify docx is valid OpenXML zip with working bookmarks & hyperlinks
        import zipfile
        with zipfile.ZipFile(docx_file, "r") as z:
            names = z.namelist()
            self.assertTrue(any("document.xml" in n for n in names))
            doc_xml = z.read("word/document.xml")
            root = ET.fromstring(doc_xml)
            ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
            bookmarks = {el.attrib.get(f"{{{ns['w']}}}name") for el in root.iter(f"{{{ns['w']}}}bookmarkStart")}
            hyperlinks = {el.attrib.get(f"{{{ns['w']}}}anchor") for el in root.iter(f"{{{ns['w']}}}hyperlink") if el.attrib.get(f"{{{ns['w']}}}anchor")}
            self.assertGreater(len(hyperlinks), 0, "DOCX has 0 internal hyperlinks")
            self.assertTrue(hyperlinks.issubset(bookmarks), f"Missing bookmarks for hyperlinks: {hyperlinks - bookmarks}")

    # -------------------------------------------------------------
    # 4. Issue 2: Arrow Lengths, Guide Grid Snapping & Anti-Collision
    # -------------------------------------------------------------
    def test_arrow_placement_compact_length_and_grid_snap(self):
        """Verify arrows are compact (<= 90px in open space) and snapped to grid."""
        target = {"x1": 200, "y1": 200, "x2": 300, "y2": 250}
        obstacles = []
        tail_x, tail_y, head_x, head_y = find_optimal_arrow_placement(
            target_box=target,
            label="1",
            obstacles=obstacles,
            img_width=1000,
            img_height=800,
            stroke_width=8,
            grid_snap=10,
        )

        length = math.sqrt((tail_x - head_x) ** 2 + (tail_y - head_y) ** 2)
        # Should be compact, never the old 120-280px
        self.assertLessEqual(length, 90.0, f"Arrow is too long: {length}px")
        # Tail coordinates must be snapped to 10px grid
        self.assertEqual(tail_x % 10, 0, f"tail_x {tail_x} not snapped to 10px grid")
        self.assertEqual(tail_y % 10, 0, f"tail_y {tail_y} not snapped to 10px grid")

    def test_arrow_placement_anti_collision(self):
        """Verify arrow routes around obstacles cleanly."""
        target = {"x1": 200, "y1": 200, "x2": 300, "y2": 250}
        # Place obstacle immediately to the left of target (blocking 180 deg)
        obstacles = [{"x1": 50, "y1": 150, "x2": 195, "y2": 300}]
        tail_x, tail_y, head_x, head_y = find_optimal_arrow_placement(
            target_box=target,
            label="1",
            obstacles=obstacles,
            img_width=1000,
            img_height=800,
            stroke_width=8,
            grid_snap=10,
        )
        # Tail should not be placed inside obstacle
        in_obs = obstacles[0]["x1"] <= tail_x <= obstacles[0]["x2"] and obstacles[0]["y1"] <= tail_y <= obstacles[0]["y2"]
        self.assertFalse(in_obs, f"Arrow tail collided with obstacle: ({tail_x}, {tail_y})")

    # -------------------------------------------------------------
    # 5. Issue 3: check_env.py in Offline / Restricted Environments
    # -------------------------------------------------------------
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

    # -------------------------------------------------------------
    # 6. DOCX Image Auto-Embedding & A4 Constraint (embed_images.py)
    # -------------------------------------------------------------
    def test_embed_images_in_docx(self):
        """Verify embed_images_in_docx converts r:link to r:embed and constrains extent dimensions."""
        import zipfile
        dummy_docx = os.path.join(self.tmp_dir, "test_embed.docx")

        doc_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
            'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing">'
            '<w:body><w:p><w:r>'
            '<w:drawing><wp:inline>'
            '<wp:extent cx="10000000" cy="8000000"/>'
            '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
            '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            '<pic:blipFill><a:blip r:link="rIdImg1"/></pic:blipFill>'
            '</pic:pic></a:graphicData></a:graphic>'
            '</wp:inline></w:drawing>'
            '</w:r></w:p></w:body></w:document>'
        )
        rels_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'<Relationship Id="rIdImg1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" '
            f'Target="file://{os.path.abspath(self.dummy_png)}" TargetMode="External"/>'
            '</Relationships>'
        )
        ct_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '</Types>'
        )

        with zipfile.ZipFile(dummy_docx, "w") as z:
            z.writestr("word/document.xml", doc_xml)
            z.writestr("word/_rels/document.xml.rels", rels_xml)
            z.writestr("[Content_Types].xml", ct_xml)

        ok = embed_images_in_docx(dummy_docx, max_w_inches=5.8)
        self.assertTrue(ok, "embed_images_in_docx failed on test docx")

        # Inspect modified docx
        with zipfile.ZipFile(dummy_docx, "r") as z:
            mod_doc = z.read("word/document.xml").decode("utf-8")
            mod_rels = z.read("word/_rels/document.xml.rels").decode("utf-8")
            namelist = z.namelist()

            # 1. r:link converted to r:embed
            self.assertIn('r:embed="rIdImg1"', mod_doc)
            self.assertNotIn('r:link="rIdImg1"', mod_doc)

            # 2. Relationship updated to internal media
            self.assertIn('Target="media/image_1.png"', mod_rels)
            self.assertNotIn('TargetMode="External"', mod_rels)

            # 3. File copied into word/media/
            self.assertIn("word/media/image_1.png", namelist)

            # 4. Dimensions constrained: max cx = 5.8 * 914400 = 5303520
            self.assertIn('cx="5303520"', mod_doc)
            self.assertIn('cy="4242816"', mod_doc)

    # -------------------------------------------------------------
    # 7. PyCairo Engine Direct Annotation (annotate_cairo.py)
    # -------------------------------------------------------------
    def test_annotate_cairo(self):
        """Verify annotate_image in annotate_cairo renders arrows, badges, and boxes without errors."""
        out_png = os.path.join(self.tmp_dir, "cairo_annotated.png")
        annotations = [
            {
                "num": "1",
                "badge": (20, 20),
                "target": (80, 80),
                "box": (60, 60, 40, 40),
            }
        ]
        ok = cairo_annotate_image(self.dummy_png, out_png, annotations)
        self.assertTrue(ok, "cairo_annotate_image returned False")
        self.assertTrue(os.path.isfile(out_png), "Output PNG was not created by Cairo annotator")
        self.assertGreater(os.path.getsize(out_png), 0, "Output PNG is empty")

    # -------------------------------------------------------------
    # 8. capture_and_annotate.py Cairo Engine Fallback
    # -------------------------------------------------------------
    def test_capture_and_annotate_cairo_engine(self):
        """Verify capture_and_annotate.py annotate succeeds using Cairo engine."""
        out_png = os.path.join(self.tmp_dir, "cap_cairo_annotated.png")
        cmd = [
            sys.executable,
            os.path.join(SCRIPTS_DIR, "capture_and_annotate.py"),
            "annotate",
            "--engine",
            "cairo",
            "--input",
            self.dummy_png,
            "--output",
            out_png,
            "--box",
            "10,10,30,30",
            "--arrow",
            "5,5,15,15,1",
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(res.returncode, 0, f"capture_and_annotate annotate via cairo failed: {res.stderr}")
        self.assertTrue(os.path.isfile(out_png), "Annotated image not generated")
        audit_file = f"{os.path.splitext(out_png)[0]}.arrows.json"
        self.assertTrue(os.path.isfile(audit_file), "Arrows audit file not generated")

    # -------------------------------------------------------------
    # 9. Standarisasi Headless LibreOffice di Sandbox (run_soffice)
    # -------------------------------------------------------------
    def test_run_soffice_sandbox_profile(self):
        """Verify run_soffice executes with isolated temporary user profile in /tmp without failing."""
        res = run_soffice(["--version"], timeout=30)
        self.assertEqual(res.returncode, 0, f"run_soffice failed: {res.stderr}")
        self.assertIn("LibreOffice", res.stdout)

    # -------------------------------------------------------------
    # 10. End-to-End Build with LibreOffice Fallback, Auto-Embed, & PDF Export
    # -------------------------------------------------------------
    def test_build_manual_with_libreoffice_and_embed(self):
        """Verify build_manual.py compiles MD, DOCX (with auto-embedded images), and PDF."""
        out_dir = os.path.join(self.tmp_dir, "manual_build_out")
        cmd = [
            sys.executable,
            os.path.join(SCRIPTS_DIR, "build_manual.py"),
            "--spec",
            self.spec_file,
            "--out-dir",
            out_dir,
            "--basename",
            "TestBuildManual",
            "--format",
            "all",
            "--export-pdf",
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(res.returncode, 0, f"build_manual.py failed: {res.stderr}\nOutput: {res.stdout}")

        md_file = os.path.join(out_dir, "TestBuildManual.md")
        docx_file = os.path.join(out_dir, "TestBuildManual.docx")
        pdf_file = os.path.join(out_dir, "TestBuildManual.pdf")

        self.assertTrue(os.path.isfile(md_file), "Markdown output missing")
        self.assertTrue(os.path.isfile(docx_file), "DOCX output missing")
        self.assertTrue(os.path.isfile(pdf_file), "PDF export missing")

        # Check DOCX embedding
        import zipfile
        with zipfile.ZipFile(docx_file, "r") as z:
            namelist = z.namelist()
            media_files = [f for f in namelist if f.startswith("word/media/")]
            self.assertGreaterEqual(len(media_files), 1, "DOCX has no embedded media in word/media/")
            doc_xml = z.read("word/document.xml").decode("utf-8")
            self.assertNotIn("r:link=", doc_xml, "DOCX still contains un-embedded r:link references")

    # -------------------------------------------------------------
    # 11. Cover Page Structure & Logo Placeholder
    # -------------------------------------------------------------
    def test_cover_page_and_logo_placeholder(self):
        """Verify cover page contains title, version, date, and localized logo placeholder followed by page break."""
        out_dir = os.path.join(self.tmp_dir, "cover_test_out")
        cmd = [
            sys.executable,
            os.path.join(SCRIPTS_DIR, "build_manual.py"),
            "--spec",
            self.spec_file,
            "--out-dir",
            out_dir,
            "--basename",
            "CoverManual",
            "--format",
            "all",
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(res.returncode, 0, f"build_manual failed: {res.stderr}")

        # Check Markdown cover (English default)
        md_file = os.path.join(out_dir, "CoverManual.md")
        with open(md_file, "r", encoding="utf-8") as f:
            md_text = f.read()
        self.assertIn("[ APPLICATION LOGO ]", md_text)
        self.assertIn("Test Manual", md_text)
        self.assertIn("1.0.0", md_text)
        self.assertIn("2026-11-02", md_text)
        self.assertIn('<div style="page-break-after: always;"></div>', md_text)

        # Check DOCX cover (English default)
        import zipfile
        docx_file = os.path.join(out_dir, "CoverManual.docx")
        with zipfile.ZipFile(docx_file, "r") as z:
            doc_xml = z.read("word/document.xml").decode("utf-8")
            self.assertIn("APPLICATION LOGO", doc_xml)
            self.assertIn("Test Manual", doc_xml)
            self.assertIn("1.0.0", doc_xml)

        # Check Indonesian localized cover placeholder
        id_spec = dict(self.sample_spec)
        id_spec["language"] = "id"
        id_spec_file = os.path.join(self.tmp_dir, "manual_spec_id.json")
        with open(id_spec_file, "w", encoding="utf-8") as f:
            json.dump(id_spec, f, indent=2)
        cmd_id = [
            sys.executable,
            os.path.join(SCRIPTS_DIR, "build_manual.py"),
            "--spec",
            id_spec_file,
            "--out-dir",
            out_dir,
            "--basename",
            "CoverManualID",
            "--format",
            "md",
        ]
        res_id = subprocess.run(cmd_id, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(res_id.returncode, 0, f"build_manual id failed: {res_id.stderr}")
        with open(os.path.join(out_dir, "CoverManualID.md"), "r", encoding="utf-8") as f:
            self.assertIn("[ LOGO APLIKASI ]", f.read())

    # -------------------------------------------------------------
    # 12. TOC & Chapter Page Breaks
    # -------------------------------------------------------------
    def test_toc_and_chapter_page_breaks(self):
        """Verify TOC is separated from cover by page break, and Chapter 1 starts on a new page."""
        out_dir = os.path.join(self.tmp_dir, "toc_page_out")
        cmd = [
            sys.executable,
            os.path.join(SCRIPTS_DIR, "build_manual.py"),
            "--spec",
            self.spec_file,
            "--out-dir",
            out_dir,
            "--basename",
            "TOCManual",
            "--format",
            "md",
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(res.returncode, 0, f"build_manual md failed: {res.stderr}")

        md_file = os.path.join(out_dir, "TOCManual.md")
        with open(md_file, "r", encoding="utf-8") as f:
            md_text = f.read()

        # Split on page-break-after
        sections = md_text.split('<div style="page-break-after: always;"></div>')
        self.assertGreaterEqual(
            len(sections),
            3,
            "Document should have at least Cover, TOC, and Chapter sections separated by page breaks",
        )
        # Section 0 is Cover
        self.assertIn("Test Manual", sections[0])
        # Section 1 is Table of Contents
        self.assertIn("Table of Contents", sections[1])
        # Section 2 is Chapter 1
        self.assertIn("Chapter 1: Introduction", sections[2])

    # -------------------------------------------------------------
    # 13. Justified Text Alignment (w:jc w:val="both")
    # -------------------------------------------------------------
    def test_justified_text_alignment(self):
        """Verify body text paragraphs and list items are formatted with justified alignment."""
        out_dir = os.path.join(self.tmp_dir, "justify_test_out")
        cmd = [
            sys.executable,
            os.path.join(SCRIPTS_DIR, "build_manual.py"),
            "--spec",
            self.spec_file,
            "--out-dir",
            out_dir,
            "--basename",
            "JustifyManual",
            "--format",
            "docx",
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(res.returncode, 0, f"build_manual docx failed: {res.stderr}")

        import zipfile
        docx_file = os.path.join(out_dir, "JustifyManual.docx")
        with zipfile.ZipFile(docx_file, "r") as z:
            doc_xml = z.read("word/document.xml").decode("utf-8")
            self.assertIn('w:val="both"', doc_xml, "DOCX does not contain justified (w:jc both) paragraph alignment")

    # -------------------------------------------------------------
    # 14. Native Bold Formatting in DOCX (No literal **)
    # -------------------------------------------------------------
    def test_markdown_bold_conversion_in_docx(self):
        """Verify markdown **bold** syntax is converted to native Word bold formatting without raw asterisks."""
        spec_copy = dict(self.sample_spec)
        spec_copy["chapters"][0]["sections"][0]["body"] = (
            "Tekan tombol **Simpan** untuk memperbarui data (See Figure 1.1)."
        )
        spec_copy["chapters"][0]["sections"][0]["figures"][0]["bullets"] = [
            "**Langkah 1**: Buka menu **Pengaturan** sistem.",
            "**Langkah 2**: Klik tautan **Ubah Data**.",
        ]
        spec_file = os.path.join(self.tmp_dir, "bold_spec.json")
        with open(spec_file, "w", encoding="utf-8") as f:
            json.dump(spec_copy, f)

        out_dir = os.path.join(self.tmp_dir, "bold_test_out")
        cmd = [
            sys.executable,
            os.path.join(SCRIPTS_DIR, "build_manual.py"),
            "--spec",
            spec_file,
            "--out-dir",
            out_dir,
            "--basename",
            "BoldManual",
            "--format",
            "docx",
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(res.returncode, 0, f"build_manual docx failed: {res.stderr}")

        import zipfile
        docx_file = os.path.join(out_dir, "BoldManual.docx")
        with zipfile.ZipFile(docx_file, "r") as z:
            doc_xml = z.read("word/document.xml").decode("utf-8")
            self.assertTrue("<w:b/>" in doc_xml or "<w:b " in doc_xml, "DOCX has no bold runs")
            self.assertNotIn("**", doc_xml, "DOCX contains literal ** markdown asterisks")

    # -------------------------------------------------------------
    # 8. Default Output Directory: docs/manual_book
    # -------------------------------------------------------------
    def test_default_out_dir_build_manual(self):
        """Verify build_manual.py defaults --out-dir to docs/manual_book."""
        cmd = [
            sys.executable,
            os.path.join(SCRIPTS_DIR, "build_manual.py"),
            "--spec",
            self.spec_file,
            "--basename",
            "DefaultDirManual",
            "--format",
            "md",
        ]
        res = subprocess.run(cmd, cwd=self.tmp_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(res.returncode, 0, f"build_manual failed: {res.stderr}")
        expected_doc = os.path.join(self.tmp_dir, "docs", "manual_book", "DefaultDirManual.md")
        self.assertTrue(os.path.exists(expected_doc), f"Expected file not found at {expected_doc}")

    def test_default_out_dir_manual_state(self):
        """Verify manual_state.py status parser defaults --out-dir to docs/manual_book."""
        from manual_state import build_parser
        parser = build_parser()
        args = parser.parse_args(["status", "--spec", self.spec_file])
        self.assertEqual(args.out_dir, "docs/manual_book")

    # -------------------------------------------------------------
    # 9. Default Paths and docs/manual_book Unified Structure
    # -------------------------------------------------------------
    def test_default_spec_build_manual(self):
        """Verify build_manual.py parser defaults --spec to docs/manual_book/manual_spec.json."""
        import argparse
        from build_manual import main
        # Test argparse configuration by inspecting build_manual parser arguments
        cmd = [
            sys.executable,
            os.path.join(SCRIPTS_DIR, "build_manual.py"),
            "--help",
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(res.returncode, 0)
        self.assertIn("docs/manual_book/manual_spec.json", res.stdout)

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

    def test_end_to_end_docs_manual_book_structure(self):
        """Verify complete workflow inside docs/manual_book/ with clean relative image paths."""
        docs_dir = os.path.join(self.tmp_dir, "docs", "manual_book")
        raw_assets = os.path.join(docs_dir, "assets", "raw")
        final_assets = os.path.join(docs_dir, "assets", "final")
        os.makedirs(raw_assets, exist_ok=True)
        os.makedirs(final_assets, exist_ok=True)

        # Place raw image and copy to final
        sample_raw = os.path.join(raw_assets, "sample_screen.png")
        sample_final = os.path.join(final_assets, "sample_screen.png")
        shutil.copy2(self.dummy_png, sample_raw)
        shutil.copy2(self.dummy_png, sample_final)

        # Create docs/manual_book/manual_spec.json
        spec_content = {
            "title": "Clean Structure Manual",
            "version": "1.0.0",
            "date": "2026-11-02",
            "language": "en",
            "chapters": [
                {
                    "number": 1,
                    "title": "Authentication",
                    "intro": "Access guide.",
                    "sections": [
                        {
                            "number": "1.1",
                            "title": "Login Screen",
                            "body": "Enter credentials (See Figure 1.1).",
                            "covers": ["feat-auth"],
                            "figures": [
                                {
                                    "id": "1.1",
                                    "title": "Main Login Screen",
                                    "image_path": "docs/manual_book/assets/final/sample_screen.png",
                                    "source": {
                                        "raw": "docs/manual_book/assets/raw/sample_screen.png",
                                        "url": "http://localhost:3000/login",
                                    },
                                    "bullets": ["**Step 1**: Enter email."],
                                }
                            ],
                        }
                    ],
                }
            ],
        }
        spec_file = os.path.join(docs_dir, "manual_spec.json")
        with open(spec_file, "w", encoding="utf-8") as f:
            json.dump(spec_content, f, indent=2)

        # 1. Run mark with default --progress
        cmd_mark = [
            sys.executable,
            os.path.join(SCRIPTS_DIR, "manual_state.py"),
            "mark",
            "--progress",
            "docs/manual_book/manual_progress.json",
            "--phase",
            "outline-approved",
        ]
        res_mark = subprocess.run(cmd_mark, cwd=self.tmp_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(res_mark.returncode, 0, f"mark failed: {res_mark.stderr}")
        self.assertTrue(os.path.exists(os.path.join(docs_dir, "manual_progress.json")))

        # 2. Run build_manual with default --spec and default --out-dir
        cmd_build = [
            sys.executable,
            os.path.join(SCRIPTS_DIR, "build_manual.py"),
            "--basename",
            "AppManual",
            "--format",
            "md",
        ]
        res_build = subprocess.run(cmd_build, cwd=self.tmp_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(res_build.returncode, 0, f"build failed: {res_build.stderr}")

        # Verify output markdown exists in docs/manual_book/AppManual.md
        md_file = os.path.join(docs_dir, "AppManual.md")
        self.assertTrue(os.path.exists(md_file), f"AppManual.md not found at {md_file}")

        # Check clean relative path in Markdown: assets/final/sample_screen.png (no workspace/ or ../../)
        with open(md_file, "r", encoding="utf-8") as f:
            md_text = f.read()
        self.assertIn("assets/final/sample_screen.png", md_text)
        self.assertNotIn("workspace/", md_text)

        # 3. Create feature inventory and run coverage with defaults
        inventory = {
            "features": [
                {"id": "feat-auth", "name": "Login Feature", "route": "/login"},
                {"id": "feat-extra", "name": "Extra Feature", "route": "/extra"},
            ]
        }
        inv_file = os.path.join(docs_dir, "feature_inventory.json")
        with open(inv_file, "w", encoding="utf-8") as f:
            json.dump(inventory, f, indent=2)

        cmd_cov = [
            sys.executable,
            os.path.join(SCRIPTS_DIR, "manual_state.py"),
            "coverage",
        ]
        res_cov = subprocess.run(cmd_cov, cwd=self.tmp_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(res_cov.returncode, 0, f"coverage failed: {res_cov.stderr}")

        # Verify gap report created at docs/manual_book/manual_gap_report.md
        report_file = os.path.join(docs_dir, "manual_gap_report.md")
        self.assertTrue(os.path.exists(report_file), f"manual_gap_report.md not found at {report_file}")
        with open(report_file, "r", encoding="utf-8") as f:
            report_text = f.read()
        self.assertIn("feat-auth", report_text)
        self.assertIn("feat-extra", report_text)

    # -------------------------------------------------------------
    # 7. Elimination of Daftar Gambar & Paper Margins / Header & Footer
    # -------------------------------------------------------------
    def test_no_list_of_figures_in_markdown(self):
        """Verify build_manual.py does not generate List of Figures / Daftar Gambar in Markdown."""
        out_dir = os.path.join(self.tmp_dir, "out_no_lof_md")
        cmd = [
            sys.executable,
            os.path.join(SCRIPTS_DIR, "build_manual.py"),
            "--spec",
            self.spec_file,
            "--out-dir",
            out_dir,
            "--basename",
            "NoLofManual",
            "--format",
            "md",
            "--verify",
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(res.returncode, 0, f"build failed: {res.stderr}")
        md_file = os.path.join(out_dir, "NoLofManual.md")
        self.assertTrue(os.path.exists(md_file))
        with open(md_file, "r", encoding="utf-8") as f:
            content = f.read()
        self.assertNotIn("List of Figures", content)
        self.assertNotIn("Daftar Gambar", content)
        self.assertIn("Table of Contents", content)

    def test_no_list_of_figures_in_docx(self):
        """Verify build_manual.py does not generate List of Figures / Daftar Gambar in DOCX."""
        out_dir = os.path.join(self.tmp_dir, "out_no_lof_docx")
        cmd = [
            sys.executable,
            os.path.join(SCRIPTS_DIR, "build_manual.py"),
            "--spec",
            self.spec_file,
            "--out-dir",
            out_dir,
            "--basename",
            "NoLofDocx",
            "--format",
            "all",
            "--verify",
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(res.returncode, 0, f"build failed: {res.stderr}")
        docx_file = os.path.join(out_dir, "NoLofDocx.docx")
        self.assertTrue(os.path.exists(docx_file))

        import zipfile
        with zipfile.ZipFile(docx_file, "r") as z:
            doc_xml = z.read("word/document.xml").decode("utf-8")
        self.assertNotIn("List of Figures", doc_xml)
        self.assertNotIn("Daftar Gambar", doc_xml)
        self.assertIn("Table of Contents", doc_xml)

    def test_apply_a4_page_setup_margins_and_distances(self):
        """Verify _oxml_make_sect_pr sets A4 page dimensions, 1-inch margins, and 0.5-inch header/footer distance."""
        from build_manual import _oxml_make_sect_pr, _w

        sect_pr = _oxml_make_sect_pr(footer_rid="rIdFooterMain", num_fmt="decimal", num_start=1, is_next_page=True)
        pg_sz = sect_pr.find(_w("pgSz"))
        pg_mar = sect_pr.find(_w("pgMar"))
        self.assertIsNotNone(pg_sz)
        self.assertIsNotNone(pg_mar)
        self.assertEqual(pg_sz.attrib.get(_w("w")), "11906")
        self.assertEqual(pg_sz.attrib.get(_w("h")), "16838")
        for side in ("top", "bottom", "left", "right"):
            self.assertEqual(pg_mar.attrib.get(_w(side)), "1440")
        self.assertEqual(pg_mar.attrib.get(_w("header")), "720")
        self.assertEqual(pg_mar.attrib.get(_w("footer")), "720")

    def test_embed_images_constrains_height_and_width(self):
        """Verify embed_images_in_docx constrains both width (<= 5.8in) and height (<= 5.2in)."""
        # Create a mock docx containing an oversized image (both wide and tall)
        import zipfile
        mock_docx = os.path.join(self.tmp_dir, "oversized.docx")
        doc_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
            'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing">'
            '<w:body>'
            '<w:p><w:r><w:drawing>'
            '<wp:inline><wp:extent cx="10000000" cy="12000000"/><a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
            '<a:graphicData><pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            '<pic:blipFill><a:blip r:link="rIdImg1"/></pic:blipFill>'
            '</pic:pic></a:graphicData></a:graphic></wp:inline>'
            '</w:drawing></w:r></w:p>'
            '</w:body></w:document>'
        )
        rels_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'<Relationship Id="rIdImg1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="file://{self.dummy_png}" TargetMode="External"/>'
            '</Relationships>'
        )
        types_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '</Types>'
        )
        with zipfile.ZipFile(mock_docx, "w") as z:
            z.writestr("word/document.xml", doc_xml)
            z.writestr("word/_rels/document.xml.rels", rels_xml)
            z.writestr("[Content_Types].xml", types_xml)

        res = embed_images_in_docx(mock_docx, max_w_inches=5.8, max_h_inches=5.2)
        self.assertTrue(res)

        with zipfile.ZipFile(mock_docx, "r") as z:
            updated_xml = z.read("word/document.xml").decode("utf-8")

        # Extract cx and cy
        import re
        m = re.search(r'<wp:extent cx="(\d+)" cy="(\d+)"', updated_xml)
        self.assertIsNotNone(m)
        cx, cy = int(m.group(1)), int(m.group(2))
        self.assertLessEqual(cx, int(5.8 * 914400))
        self.assertLessEqual(cy, int(5.2 * 914400))

    # -------------------------------------------------------------
    # Regression Tests for Audit Fixes
    # -------------------------------------------------------------
    def test_cairo_auto_adjust_collision_nudge_y2(self):
        """Verify Cairo fallback fake_target uses ay2 + 10 (not ax2 + 10) when nudging colliding arrows."""
        import struct
        import zlib

        # Create a 400x200 PNG so ax2=320, ay2=100 has a large difference between ax2 and ay2
        wide_png = os.path.join(self.tmp_dir, "wide.png")
        w, h = 400, 200
        raw_data = b"".join(b"\x00" + b"\xff\xff\xff" * w for _ in range(h))
        ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)

        def _chunk(ctype, data):
            return (
                struct.pack(">I", len(data))
                + ctype
                + data
                + struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)
            )

        with open(wide_png, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw_data)) + _chunk(b"IEND", b""))

        # Create layout sidecar with a large obstacle covering the arrow tail and local nudge region
        layout_file = os.path.join(self.tmp_dir, "wide.layout.json")
        with open(layout_file, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "text_rects": [
                        {"x1": 180, "y1": 20, "x2": 310, "y2": 180, "text": "Obstacle"}
                    ]
                },
                f,
            )

        out_png = os.path.join(self.tmp_dir, "wide_cairo_out.png")
        cmd = [
            sys.executable,
            os.path.join(SCRIPTS_DIR, "capture_and_annotate.py"),
            "annotate",
            "--engine",
            "cairo",
            "--input",
            wide_png,
            "--output",
            out_png,
            "--arrow",
            "250,100,320,100,1",
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(res.returncode, 0, f"annotate failed: {res.stderr}")
        self.assertIn("[AUTO-ADJUST]", res.stdout)

        audit_path = os.path.join(self.tmp_dir, "wide_cairo_out.arrows.json")
        with open(audit_path, "r", encoding="utf-8") as f:
            audit = json.load(f)
        arrow = audit["arrows"][0]
        # Head y2 should stay near ay2=100 (within [90, 110]), never distorted toward ax2=320
        self.assertLessEqual(abs(arrow["y2"] - 100.0), 15.0, f"Distorted arrow y2: {arrow}")

    def test_verify_outputs_exits_nonzero_on_broken_links(self):
        """Verify verify_outputs returns False and build_manual.py exits non-zero on broken outputs."""
        from build_manual import verify_outputs

        broken_md = os.path.join(self.tmp_dir, "broken.md")
        with open(broken_md, "w", encoding="utf-8") as f:
            f.write("# Manual\n- [Broken Link](#umg-ch-99)\n---\n*Page 1*\n")
        self.assertFalse(verify_outputs(md_path=broken_md))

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

    def test_libreoffice_html_escaping(self):
        """Verify special characters (&, <, >) in titles/captions are safely escaped in build_docx_via_libreoffice."""
        special_spec = json.loads(json.dumps(self.sample_spec))
        special_spec["title"] = "Manual <Admin & Ops>"
        special_spec["subtitle"] = "Role: R&D / <QA>"
        special_spec["chapters"][0]["title"] = "Auth & <Security>"
        special_spec["chapters"][0]["sections"][0]["title"] = "Login <Portal> & SSO"
        special_spec["chapters"][0]["sections"][0]["figures"][0]["title"] = 'Screen "A" & <B>'

        spec_path = os.path.join(self.tmp_dir, "special_spec.json")
        with open(spec_path, "w", encoding="utf-8") as f:
            json.dump(special_spec, f)

        out_dir = os.path.join(self.tmp_dir, "special_out")
        cmd = [
            sys.executable,
            os.path.join(SCRIPTS_DIR, "build_manual.py"),
            "--spec",
            spec_path,
            "--out-dir",
            out_dir,
            "--basename",
            "SpecialManual",
            "--format",
            "docx",
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(res.returncode, 0, f"build_manual failed: {res.stderr}")
        docx_path = os.path.join(out_dir, "SpecialManual.docx")
        self.assertTrue(os.path.isfile(docx_path))

    # -------------------------------------------------------------
    # Phase 2 Root-Cause Regression Tests (manual_book Audit)
    # -------------------------------------------------------------
    def test_stdlib_oxml_three_sections_roman_and_dot_leaders(self):
        """Verify native stdlib OpenXML builder emits 3 A4 sections, Roman TOC, 9026 dot leaders, PAGEREF, and '→' normalization."""
        import zipfile

        arrow_spec = json.loads(json.dumps(self.sample_spec))
        arrow_spec["chapters"][0]["sections"][0]["figures"][0]["bullets"] = [
            "**1. Tombol Log in** -> Klik untuk masuk ke sistem."
        ]
        spec_path = os.path.join(self.tmp_dir, "oxml_spec.json")
        with open(spec_path, "w", encoding="utf-8") as f:
            json.dump(arrow_spec, f)

        out_dir = os.path.join(self.tmp_dir, "oxml_out")
        cmd = [
            sys.executable,
            os.path.join(SCRIPTS_DIR, "build_manual.py"),
            "--spec",
            spec_path,
            "--out-dir",
            out_dir,
            "--basename",
            "OxmlManual",
            "--format",
            "all",
            "--verify",
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(res.returncode, 0, f"build_manual failed: {res.stderr}\n{res.stdout}")

        docx_file = os.path.join(out_dir, "OxmlManual.docx")
        with zipfile.ZipFile(docx_file, "r") as zf:
            doc_bytes = zf.read("word/document.xml")
        doc_str = doc_bytes.decode("utf-8")
        root = ET.fromstring(doc_bytes)
        w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

        sect_prs = list(root.iter(f"{w}sectPr"))
        self.assertEqual(len(sect_prs), 3, f"Expected 3 sectPr blocks (Cover, TOC, Main), got {len(sect_prs)}")
        self.assertIsNone(sect_prs[0].find(f"{w}footerReference"), "Cover section must not have a footer")

        pg_toc = sect_prs[1].find(f"{w}pgNumType")
        self.assertIsNotNone(pg_toc)
        self.assertEqual(pg_toc.attrib.get(f"{w}fmt"), "lowerRoman")
        self.assertEqual(pg_toc.attrib.get(f"{w}start"), "1")

        pg_main = sect_prs[2].find(f"{w}pgNumType")
        self.assertIsNotNone(pg_main)
        self.assertEqual(pg_main.attrib.get(f"{w}fmt"), "decimal")
        self.assertEqual(pg_main.attrib.get(f"{w}start"), "1")

        self.assertIn("PAGEREF umgCh1", doc_str)
        self.assertIn('w:leader="dot"', doc_str)
        self.assertIn('w:pos="9026"', doc_str)
        self.assertIn("→", doc_str)
        self.assertNotIn("->", doc_str)

        for tbl_w in root.iter(f"{w}tblW"):
            if tbl_w.attrib.get(f"{w}type") == "dxa":
                self.assertLessEqual(int(tbl_w.attrib.get(f"{w}w", "0")), 9026)

    def test_pass2_exact_page_numbers_via_pdftotext(self):
        """Verify 2-pass PDF compilation populates exact multi-page section numbers and Roman 'i' footer."""
        if not (shutil.which("soffice") or shutil.which("libreoffice")) or not shutil.which("pdftotext"):
            self.skipTest("LibreOffice or pdftotext not available in environment")

        # Create a 1280x800 PNG so two sections with figures span 2 pages in Chapter 1
        import cairo

        tall_fig = os.path.join(self.tmp_dir, "screen_1280.png")
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1280, 800)
        ctx = cairo.Context(surf)
        ctx.set_source_rgb(0.97, 0.98, 1.0)
        ctx.paint()
        surf.write_to_png(tall_fig)
        rel_fig = os.path.relpath(tall_fig, os.getcwd())

        multi_spec = {
            "title": "Multi Page Accuracy Manual",
            "subtitle": "Verification of 2-Pass PDF TOC Numbers",
            "version": "1.0.0",
            "date": "2026-11-07",
            "language": "id",
            "chapters": [
                {
                    "number": 1,
                    "title": "Akses Sistem",
                    "intro": "Bab pembuka untuk menguji akurasi halaman pada Daftar Isi.",
                    "sections": [
                        {
                            "number": "1.1",
                            "title": "Bagian Pertama Halaman Satu",
                            "body": "Penjelasan bagian pertama secara lengkap (Lihat Gambar 1.1).",
                            "figures": [
                                {
                                    "id": "1.1",
                                    "title": "Layar Pertama",
                                    "image_path": rel_fig,
                                    "bullets": [
                                        "**1. Kolom Email**: Masukkan alamat email kerja Anda.",
                                        "**2. Kolom Kata Sandi**: Masukkan kata sandi akun Anda.",
                                        "**3. Tombol Log in**: Klik untuk membuka halaman utama.",
                                    ],
                                }
                            ],
                        },
                        {
                            "number": "1.2",
                            "title": "Bagian Kedua Halaman Berikutnya",
                            "body": "Penjelasan bagian kedua yang berada di halaman kedua (Lihat Gambar 1.2).",
                            "figures": [
                                {
                                    "id": "1.2",
                                    "title": "Layar Kedua",
                                    "image_path": rel_fig,
                                    "bullets": [
                                        "**1. Menu Profil**: Buka pengaturan profil pengguna.",
                                        "**2. Tombol Save**: Klik untuk menyimpan perubahan.",
                                    ],
                                }
                            ],
                        },
                    ],
                }
            ],
        }
        spec_path = os.path.join(self.tmp_dir, "multi_spec.json")
        with open(spec_path, "w", encoding="utf-8") as f:
            json.dump(multi_spec, f)

        out_dir = os.path.join(self.tmp_dir, "multi_out")
        cmd = [
            sys.executable,
            os.path.join(SCRIPTS_DIR, "build_manual.py"),
            "--spec",
            spec_path,
            "--out-dir",
            out_dir,
            "--basename",
            "MultiManual",
            "--format",
            "all",
            "--export-pdf",
            "--verify",
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(res.returncode, 0, f"build_manual failed: {res.stderr}\n{res.stdout}")
        self.assertIn("Resolved", res.stdout)

        pdf_file = os.path.join(out_dir, "MultiManual.pdf")
        proc = subprocess.run(
            ["pdftotext", pdf_file, "-"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
        )
        pages = proc.stdout.split("\x0c")
        if pages and pages[-1] == "":
            pages = pages[:-1]
        self.assertGreaterEqual(len(pages), 4, f"Expected >= 4 PDF pages, got {len(pages)}")
        # Page 1 (idx 0): Cover without page number
        self.assertIn("Multi Page Accuracy Manual", pages[0])
        # Page 2 (idx 1): Daftar Isi with Roman numeral 'i' and section 1.2 mapped to page 2
        self.assertIn("Daftar Isi", pages[1])
        self.assertRegex(pages[1].strip(), r"\bi\s*$")
        self.assertRegex(pages[1], r"1\.2 Bagian Kedua Halaman Berikutnya.*2")
        # Page 3 (idx 2): Bab 1 starts on page '1'
        self.assertIn("Bab 1: Akses Sistem", pages[2])
        self.assertRegex(pages[2].strip(), r"\b1\s*$")

    def test_cairo_pixel_obstacle_avoidance_without_layout_json(self):
        """Verify Cairo engine detects heading pixels and places button arrows in clear space without .layout.json."""
        import cairo

        raw_png = os.path.join(self.tmp_dir, "appearance_mock.png")
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 800, 500)
        ctx = cairo.Context(surf)
        ctx.set_source_rgb(1.0, 1.0, 1.0)
        ctx.paint()

        # Draw dark heading text directly above 3 horizontal buttons (y=155..195)
        ctx.set_source_rgb(0.08, 0.1, 0.15)
        ctx.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(20)
        ctx.move_to(250, 170)
        ctx.show_text("Appearance settings")
        ctx.set_font_size(14)
        ctx.move_to(250, 194)
        ctx.show_text("Update your account's appearance settings")

        # Draw 3 buttons at y=218..252 with clean white space below (y=260..480)
        for bx, lbl in ((250, "Light"), (340, "Dark"), (430, "System")):
            ctx.set_source_rgb(0.94, 0.95, 0.97)
            ctx.rectangle(bx, 218, 82, 34)
            ctx.fill_preserve()
            ctx.set_source_rgb(0.75, 0.78, 0.82)
            ctx.set_line_width(1.5)
            ctx.stroke()
            ctx.set_source_rgb(0.1, 0.12, 0.16)
            ctx.set_font_size(13)
            ctx.move_to(bx + 18, 240)
            ctx.show_text(lbl)

        surf.write_to_png(raw_png)

        out_png = os.path.join(self.tmp_dir, "appearance_out.png")
        cmd = [
            sys.executable,
            os.path.join(SCRIPTS_DIR, "capture_and_annotate.py"),
            "annotate",
            "--auto",
            "--engine",
            "cairo",
            "--input",
            raw_png,
            "--output",
            out_png,
            "--target",
            "250,218,332,252,1",
            "--target",
            "340,218,422,252,2",
            "--target",
            "430,218,512,252,3",
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(res.returncode, 0, f"annotate failed: {res.stderr}")

        audit_file = os.path.join(self.tmp_dir, "appearance_out.arrows.json")
        with open(audit_file, "r", encoding="utf-8") as f:
            audit = json.load(f)
        self.assertEqual(audit["unresolved_collisions"], 0, f"Collisions remained: {audit}")
        for arr in audit["arrows"]:
            # None of the badge centers (x1, y1) may sit on top of the heading band (x=240..560, y=145..205)
            in_heading = (240 <= arr["x1"] <= 560) and (145 <= arr["y1"] <= 205)
            self.assertFalse(in_heading, f"Badge occluded heading text: {arr}")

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

    def test_batch_annotate_from_spec(self):
        """Verify capture_and_annotate.py annotate --auto --spec processes all figures in one invocation."""
        import cairo

        docs_dir = os.path.join(self.tmp_dir, "batch_docs")
        raw_dir = os.path.join(docs_dir, "assets", "raw")
        fin_dir = os.path.join(docs_dir, "assets", "final")
        os.makedirs(raw_dir, exist_ok=True)

        for name in ("fig1", "fig2"):
            raw_p = os.path.join(raw_dir, f"{name}.png")
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 600, 400)
            ctx = cairo.Context(surf)
            ctx.set_source_rgb(1.0, 1.0, 1.0)
            ctx.paint()
            surf.write_to_png(raw_p)
            layout_p = os.path.join(raw_dir, f"{name}.layout.json")
            with open(layout_p, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "text_rects": [],
                        "target_boxes": [{"x1": 220, "y1": 160, "x2": 340, "y2": 200, "label": "1"}],
                    },
                    f,
                )

        batch_spec = {
            "title": "Batch Spec",
            "chapters": [
                {
                    "number": 1,
                    "title": "Chapter 1",
                    "sections": [
                        {
                            "number": "1.1",
                            "title": "Sec 1",
                            "body": "Body (See Figure 1.1) and (See Figure 1.2).",
                            "figures": [
                                {
                                    "id": "1.1",
                                    "title": "Fig 1",
                                    "image_path": "assets/final/fig1.png",
                                    "source": {"raw": "assets/raw/fig1.png"},
                                },
                                {
                                    "id": "1.2",
                                    "title": "Fig 2",
                                    "image_path": "assets/final/fig2.png",
                                    "source": {"raw": "assets/raw/fig2.png"},
                                },
                            ],
                        }
                    ],
                }
            ],
        }
        spec_p = os.path.join(docs_dir, "manual_spec.json")
        with open(spec_p, "w", encoding="utf-8") as f:
            json.dump(batch_spec, f)

        cmd = [
            sys.executable,
            os.path.join(SCRIPTS_DIR, "capture_and_annotate.py"),
            "annotate",
            "--auto",
            "--draw-target-boxes",
            "--spec",
            spec_p,
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(res.returncode, 0, f"batch annotate failed: {res.stderr}\n{res.stdout}")
        for name in ("fig1", "fig2"):
            self.assertTrue(os.path.isfile(os.path.join(fin_dir, f"{name}.png")))
            self.assertTrue(os.path.isfile(os.path.join(fin_dir, f"{name}.arrows.json")))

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

    def test_docx_multipara_and_callout_blockquote(self):
        """Verify build_manual.py splits \\n\\n paragraphs and renders > callout blockquotes in DOCX."""
        import zipfile

        rich_spec = json.loads(json.dumps(self.sample_spec))
        rich_spec["chapters"][0]["sections"][0]["body"] = (
            "First paragraph explaining the screen.\n\n"
            "> **Note:** Keep your password private (See Figure 1.1)."
        )
        spec_p = os.path.join(self.tmp_dir, "rich_spec.json")
        with open(spec_p, "w", encoding="utf-8") as f:
            json.dump(rich_spec, f)

        out_dir = os.path.join(self.tmp_dir, "rich_out")
        res = subprocess.run(
            [
                sys.executable,
                os.path.join(SCRIPTS_DIR, "build_manual.py"),
                "--spec",
                spec_p,
                "--out-dir",
                out_dir,
                "--basename",
                "RichManual",
                "--format",
                "docx",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.assertEqual(res.returncode, 0, f"build_manual failed: {res.stderr}")
        with zipfile.ZipFile(os.path.join(out_dir, "RichManual.docx"), "r") as zf:
            doc_xml = zf.read("word/document.xml").decode("utf-8")
        self.assertIn("First paragraph explaining the screen.", doc_xml)
        self.assertIn("Keep your password private", doc_xml)
        self.assertIn('w:fill="F8FAFC"', doc_xml)
        self.assertIn('w:color="3B82F6"', doc_xml)
        self.assertNotIn("&gt; **Note:**", doc_xml)

    def test_high_dpi_annotation_auto_scaling(self):
        """Verify high-DPI (2880x1800) screenshots scale arrow placement and Cairo badges proportionally."""
        import cairo

        # 1. Placement lengths should scale proportionally (> 90px on 2880x1800 vs <= 90px on 1000x800)
        target = {"x1": 1000.0, "y1": 800.0, "x2": 1400.0, "y2": 880.0}
        tx1, ty1, tx2, ty2 = find_optimal_arrow_placement(
            target_box=target,
            label="1",
            obstacles=[],
            img_width=2880,
            img_height=1800,
        )
        length = math.hypot(tx1 - tx2, ty1 - ty2)
        self.assertGreater(length, 90.0, f"High-DPI arrow length was not scaled: {length}px")

        # 2. End-to-end Cairo CLI annotation on 2880x1800 PNG should succeed with zero unresolved collisions
        raw_hd = os.path.join(self.tmp_dir, "hd_2880.png")
        out_hd = os.path.join(self.tmp_dir, "hd_2880_out.png")
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 2880, 1800)
        ctx = cairo.Context(surf)
        ctx.set_source_rgb(1.0, 1.0, 1.0)
        ctx.paint()
        surf.write_to_png(raw_hd)

        res = subprocess.run(
            [
                sys.executable,
                os.path.join(SCRIPTS_DIR, "capture_and_annotate.py"),
                "annotate",
                "--auto",
                "--draw-target-boxes",
                "--engine",
                "cairo",
                "--input",
                raw_hd,
                "--output",
                out_hd,
                "--target",
                "1000,800,1400,880,1",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.assertEqual(res.returncode, 0, f"High-DPI Cairo annotate failed: {res.stderr}")
        with open(os.path.join(self.tmp_dir, "hd_2880_out.arrows.json"), "r", encoding="utf-8") as f:
            audit = json.load(f)
        self.assertEqual(audit["unresolved_collisions"], 0)
        arr = audit["arrows"][0]
        self.assertGreater(math.hypot(arr["x1"] - arr["x2"], arr["y1"] - arr["y2"]), 90.0)

    # -------------------------------------------------------------
    # 10. Typography, Font Portability, Alignment & Portrait Sizing
    # -------------------------------------------------------------
    def test_docx_fonts_default_and_custom(self):
        """Verify DOCX defaults to Arial/Courier New with zero DejaVu, and supports custom fonts."""
        import zipfile
        from build_manual import build_docx_stdlib_oxml

        spec_default = json.loads(json.dumps(self.sample_spec))
        spec_default["chapters"][0]["sections"][0]["body"] = (
            "Run `manual-cli` and click **Save** (See Figure 1.1)."
        )
        docx_default = os.path.join(self.tmp_dir, "fonts_default.docx")
        build_docx_stdlib_oxml(spec_default, docx_default)

        w_ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        with zipfile.ZipFile(docx_default, "r") as zf:
            for name in zf.namelist():
                if name.startswith("word/") and name.endswith(".xml"):
                    raw_xml = zf.read(name).decode("utf-8")
                    self.assertNotIn("DejaVu", raw_xml, f"Residual DejaVu found in {name}")

            styles_root = ET.fromstring(zf.read("word/styles.xml"))
            num_root = ET.fromstring(zf.read("word/numbering.xml"))
            ftr1_root = ET.fromstring(zf.read("word/footer1.xml"))
            doc_root = ET.fromstring(zf.read("word/document.xml"))

        default_rfonts = styles_root.find(f".//{w_ns}docDefaults//{w_ns}rFonts")
        self.assertIsNotNone(default_rfonts)
        self.assertEqual(default_rfonts.attrib.get(f"{w_ns}ascii"), "Arial")
        self.assertEqual(default_rfonts.attrib.get(f"{w_ns}hAnsi"), "Arial")
        self.assertEqual(default_rfonts.attrib.get(f"{w_ns}cs"), "Arial")

        num_rfonts = num_root.find(f".//{w_ns}rFonts")
        self.assertIsNotNone(num_rfonts)
        self.assertEqual(num_rfonts.attrib.get(f"{w_ns}ascii"), "Arial")

        ftr_rfonts = ftr1_root.find(f".//{w_ns}rFonts")
        self.assertIsNotNone(ftr_rfonts)
        self.assertEqual(ftr_rfonts.attrib.get(f"{w_ns}ascii"), "Arial")

        run_fonts = {}
        for r in doc_root.iter(f"{w_ns}r"):
            rf = r.find(f"{w_ns}rPr/{w_ns}rFonts")
            t = r.find(f"{w_ns}t")
            if rf is not None and t is not None and t.text:
                run_fonts[t.text] = rf.attrib.get(f"{w_ns}ascii")
        self.assertEqual(run_fonts.get("manual-cli"), "Courier New")
        self.assertEqual(run_fonts.get("Test Manual"), "Arial")

        # Custom font family (including XML-escapable ampersand)
        spec_custom = json.loads(json.dumps(spec_default))
        spec_custom["font_family"] = "Georgia & Co"
        spec_custom["code_font_family"] = "Consolas"
        docx_custom = os.path.join(self.tmp_dir, "fonts_custom.docx")
        build_docx_stdlib_oxml(spec_custom, docx_custom)

        with zipfile.ZipFile(docx_custom, "r") as zf:
            styles_custom = ET.fromstring(zf.read("word/styles.xml"))
            num_custom = ET.fromstring(zf.read("word/numbering.xml"))
            doc_custom = ET.fromstring(zf.read("word/document.xml"))

        self.assertEqual(
            styles_custom.find(f".//{w_ns}docDefaults//{w_ns}rFonts").attrib.get(f"{w_ns}ascii"),
            "Georgia & Co",
        )
        self.assertEqual(
            num_custom.find(f".//{w_ns}rFonts").attrib.get(f"{w_ns}ascii"),
            "Georgia & Co",
        )
        custom_fonts = {
            r.find(f"{w_ns}t").text: r.find(f"{w_ns}rPr/{w_ns}rFonts").attrib.get(f"{w_ns}ascii")
            for r in doc_custom.iter(f"{w_ns}r")
            if r.find(f"{w_ns}t") is not None
            and r.find(f"{w_ns}t").text
            and r.find(f"{w_ns}rPr/{w_ns}rFonts") is not None
        }
        self.assertEqual(custom_fonts.get("manual-cli"), "Consolas")
        self.assertEqual(custom_fonts.get("Test Manual"), "Georgia & Co")

    def test_docx_typography_sizes_and_caption_style(self):
        """Verify exact w:sz half-point values across all elements and bold-label/regular-title caption."""
        import zipfile
        from build_manual import TYPOGRAPHY, build_docx_stdlib_oxml

        spec = json.loads(json.dumps(self.sample_spec))
        spec["chapters"][0]["sections"][0]["body"] = (
            "Run `cli-check` now (See Figure 1.1)."
        )
        docx_path = os.path.join(self.tmp_dir, "typography.docx")
        build_docx_stdlib_oxml(spec, docx_path)

        self.assertEqual(TYPOGRAPHY["subsection"], 24)

        w_ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        with zipfile.ZipFile(docx_path, "r") as zf:
            doc_root = ET.fromstring(zf.read("word/document.xml"))
            styles_root = ET.fromstring(zf.read("word/styles.xml"))
            ftr_root = ET.fromstring(zf.read("word/footer1.xml"))

        def _find_run_props(target_text):
            for r in doc_root.iter(f"{w_ns}r"):
                t = r.find(f"{w_ns}t")
                if t is not None and t.text == target_text:
                    rpr = r.find(f"{w_ns}rPr")
                    sz = rpr.find(f"{w_ns}sz").attrib.get(f"{w_ns}val")
                    return (
                        sz,
                        rpr.find(f"{w_ns}b") is not None,
                        rpr.find(f"{w_ns}i") is not None,
                    )
            self.fail(f"Run with text {target_text!r} not found")

        self.assertEqual(_find_run_props("[ APPLICATION LOGO ]"), ("26", True, False))
        self.assertEqual(_find_run_props("Test Manual"), ("52", True, False))
        self.assertEqual(_find_run_props("Automated Test Suite"), ("26", False, False))
        self.assertEqual(_find_run_props("Version: 1.0.0   |   Last Updated: 2026-11-02"), ("20", False, False))
        self.assertEqual(_find_run_props("Table of Contents"), ("36", True, False))
        self.assertEqual(_find_run_props("Chapter 1: Introduction")[0], "22")
        self.assertEqual(_find_run_props("1.1 First Section")[0], "21")  # TOC section vs body heading below

        # Verify all Chapter 1 / Section 1.1 / Body / Bullet / Code / Caption sizes
        sz_by_text = {}
        for p in doc_root.iter(f"{w_ns}p"):
            for r in p.iter(f"{w_ns}r"):
                t = r.find(f"{w_ns}t")
                sz_el = r.find(f"{w_ns}rPr/{w_ns}sz")
                if t is not None and t.text and sz_el is not None:
                    sz_by_text.setdefault(t.text, []).append(sz_el.attrib.get(f"{w_ns}val"))

        self.assertIn("36", sz_by_text["Chapter 1: Introduction"])
        self.assertIn("28", sz_by_text["1.1 First Section"])
        self.assertEqual(sz_by_text["Welcome to test manual."], ["22"])
        self.assertEqual(sz_by_text["Run "], ["22"])
        self.assertEqual(sz_by_text["cli-check"], ["20"])
        self.assertEqual(sz_by_text["Step 1"], ["22"])
        self.assertEqual(sz_by_text[": Click the button."], ["22"])

        # Caption split into bold label + regular title at 9.5pt (19 half-pt)
        self.assertEqual(_find_run_props("Figure 1.1:"), ("19", True, False))
        self.assertEqual(_find_run_props(" Sample Screenshot"), ("19", False, False))

        # Verify footer and styles.xml sizes + line spacing 288
        ftr_sz = ftr_root.find(f".//{w_ns}sz").attrib.get(f"{w_ns}val")
        self.assertEqual(ftr_sz, "18")
        doc_def_sz = styles_root.find(f".//{w_ns}docDefaults//{w_ns}sz").attrib.get(f"{w_ns}val")
        self.assertEqual(doc_def_sz, "22")

        style_sizes = {}
        for st in styles_root.findall(f"{w_ns}style"):
            sid = st.attrib.get(f"{w_ns}styleId")
            sz_el = st.find(f"{w_ns}rPr/{w_ns}sz")
            if sz_el is not None:
                style_sizes[sid] = sz_el.attrib.get(f"{w_ns}val")
        self.assertEqual(style_sizes.get("Heading1"), "36")
        self.assertEqual(style_sizes.get("Heading2"), "28")

        # Line spacing 288 on prose and bullet paragraphs
        spacings = [
            sp.attrib.get(f"{w_ns}line")
            for p in doc_root.iter(f"{w_ns}p")
            for sp in p.findall(f"{w_ns}pPr/{w_ns}spacing")
            if p.find(f"{w_ns}pPr/{w_ns}pStyle") is not None
            and p.find(f"{w_ns}pPr/{w_ns}pStyle").attrib.get(f"{w_ns}val") == "ListBullet"
        ]
        self.assertEqual(spacings, ["288"])

    def test_a4_image_dimensions_landscape_portrait_and_logo(self):
        """Verify _calc_a4_image_dimensions defaults (6.0x4.0), portrait_max_h (5.0), and logo bounds."""
        import struct

        def _make_png(name, width, height):
            p = os.path.join(self.tmp_dir, name)
            head = (
                b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
                + struct.pack(">II", width, height)
                + b"\x08\x02\x00\x00\x00"
            )
            with open(p, "wb") as f:
                f.write(head + b"\x00" * 64)
            return p

        land_png = _make_png("land_1440x900.png", 1440, 900)
        port_png = _make_png("port_390x844.png", 390, 844)
        logo_port_png = _make_png("logo_200x300.png", 200, 300)

        self.assertEqual(_calc_a4_image_dimensions(land_png), (6.0, 3.75))
        self.assertEqual(_calc_a4_image_dimensions(port_png, portrait_max_h=5.0), (2.31, 5.0))
        self.assertEqual(_calc_a4_image_dimensions(logo_port_png, max_w=2.4, max_h=1.2), (0.8, 1.2))

    def test_text_align_option_and_validation(self):
        """Verify text_align='left' updates DOCX and Markdown, and invalid values fail."""
        import zipfile

        left_spec = json.loads(json.dumps(self.sample_spec))
        left_spec["text_align"] = "left"
        left_spec_p = os.path.join(self.tmp_dir, "left_spec.json")
        with open(left_spec_p, "w", encoding="utf-8") as f:
            json.dump(left_spec, f)

        out_dir = os.path.join(self.tmp_dir, "left_out")
        res = subprocess.run(
            [
                sys.executable,
                os.path.join(SCRIPTS_DIR, "build_manual.py"),
                "--spec",
                left_spec_p,
                "--out-dir",
                out_dir,
                "--basename",
                "LeftManual",
                "--format",
                "all",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.assertEqual(res.returncode, 0, f"left build failed: {res.stderr}")

        with open(os.path.join(out_dir, "LeftManual.md"), "r", encoding="utf-8") as f:
            md_text = f.read()
        self.assertIn("text-align: left;", md_text)
        self.assertNotIn("text-align: justify;", md_text)

        with zipfile.ZipFile(os.path.join(out_dir, "LeftManual.docx"), "r") as zf:
            doc_xml = zf.read("word/document.xml").decode("utf-8")
        self.assertIn('w:val="left"', doc_xml)
        self.assertNotIn('w:val="both"', doc_xml)

        bad_spec = json.loads(json.dumps(self.sample_spec))
        bad_spec["text_align"] = "center"
        bad_spec_p = os.path.join(self.tmp_dir, "bad_align.json")
        with open(bad_spec_p, "w", encoding="utf-8") as f:
            json.dump(bad_spec, f)
        res_bad = subprocess.run(
            [
                sys.executable,
                os.path.join(SCRIPTS_DIR, "build_manual.py"),
                "--spec",
                bad_spec_p,
                "--out-dir",
                out_dir,
                "--basename",
                "BadManual",
                "--format",
                "md",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.assertNotEqual(res_bad.returncode, 0)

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
