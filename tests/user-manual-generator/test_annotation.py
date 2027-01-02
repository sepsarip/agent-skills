#!/usr/bin/env python3
"""Focused unit tests for user-manual-generator (test_annotation)."""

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


class TestAnnotation(unittest.TestCase):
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


    def test_annotate_cairo_loads_layout_sidecar(self):
        """Verify annotate_cairo loads <input>.layout.json when present."""
        from _umg.annotator import load_layout_sidecar
        layout_p = f"{os.path.splitext(self.dummy_png)[0]}.layout.json"
        with open(layout_p, "w", encoding="utf-8") as f:
            json.dump({"text_rects": [{"x1": 1, "y1": 2, "x2": 10, "y2": 12}]}, f)
        loaded = load_layout_sidecar(self.dummy_png)
        self.assertIsNotNone(loaded)
        self.assertEqual(len(loaded["text_rects"]), 1)

    def test_capture_text_rects_excludes_text_field(self):
        """Verify _capture_single_page writes numeric-only geometry to text_rects without text."""
        from capture_and_annotate import _capture_single_page

        captured_scripts = []

        class _FakePage:
            def goto(self, url, wait_until=None):
                pass

            def wait_for_timeout(self, ms):
                pass

            def evaluate(self, script):
                captured_scripts.append(script)
                if "createTreeWalker" in script:
                    return [{"x": 10, "y": 20, "w": 50, "h": 15, "text": "secret"}]
                return None

            def screenshot(self, **kwargs):
                with open(kwargs["path"], "wb") as f:
                    f.write(b"png")

        out_png = os.path.join(self.tmp_dir, "capture.png")
        _capture_single_page(
            page=_FakePage(),
            url="http://localhost:3000",
            out_path=out_png,
            width=1440,
            height=900,
            scale=2,
            wait_ms=0,
            full_page=False,
            mask_selectors=[],
            target_specs=[],
        )

        walker_scripts = [s for s in captured_scripts if "createTreeWalker" in s]
        self.assertEqual(len(walker_scripts), 1)
        self.assertNotIn("text:", walker_scripts[0])
        self.assertNotIn("slice(0, 30)", walker_scripts[0])

        layout_path = os.path.join(self.tmp_dir, "capture.layout.json")
        with open(layout_path, "r", encoding="utf-8") as f:
            layout = json.load(f)
        self.assertEqual(len(layout["text_rects"]), 1)
        rect = layout["text_rects"][0]
        self.assertEqual(set(rect.keys()), {"x1", "y1", "x2", "y2"})
        self.assertNotIn("text", rect)
        for coord in rect.values():
            self.assertIsInstance(coord, (int, float))
        self.assertEqual(rect, {"x1": 20, "y1": 40, "x2": 120, "y2": 70})

if __name__ == "__main__":
    unittest.main()
