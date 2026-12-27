"""Pure stdlib image header size inspection and A4 bounding calculations."""

from __future__ import annotations

import os
import struct
import sys
from typing import Optional, Tuple

MAX_IMG_W = 6.0
MAX_IMG_H = 4.0
DEFAULT_PORTRAIT_MAX_H = 5.0


def read_image_pixel_size(img_path: str) -> Tuple[int, int]:
    """Read (width, height) in pixels from PNG/JPEG headers using stdlib only."""
    try:
        with open(img_path, "rb") as f:
            head = f.read(32)
            if len(head) >= 24 and head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
                w, h = struct.unpack(">II", head[16:24])
                return int(w), int(h)
            if len(head) >= 2 and head[:2] == b"\xff\xd8":
                f.seek(2)
                while True:
                    marker_start = f.read(1)
                    if not marker_start:
                        break
                    if marker_start != b"\xff":
                        continue
                    marker = f.read(1)
                    while marker == b"\xff":
                        marker = f.read(1)
                    if not marker:
                        break
                    m_byte = marker[0]
                    if m_byte in (0xD8, 0xD9) or (0xD0 <= m_byte <= 0xD7):
                        continue
                    seg_len_raw = f.read(2)
                    if len(seg_len_raw) < 2:
                        break
                    seg_len = struct.unpack(">H", seg_len_raw)[0]
                    if m_byte in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                        sof = f.read(5)
                        if len(sof) == 5:
                            _, h, w = struct.unpack(">BHH", sof)
                            return int(w), int(h)
                        break
                    if seg_len < 2:
                        break
                    f.seek(seg_len - 2, os.SEEK_CUR)
    except (OSError, struct.error, ValueError) as err:
        print(
            f"[WARNING] Could not read image dimensions from '{img_path}': {err}; falling back to 1600x900.",
            file=sys.stderr,
        )
    return 1600, 900


def calc_a4_image_dimensions(
    img_path: str,
    max_w: float = MAX_IMG_W,
    max_h: float = MAX_IMG_H,
    portrait_max_h: Optional[float] = None,
) -> Tuple[float, float]:
    """Calculate scaled (width_in, height_in) strictly within A4 printable bounds."""
    w_px, h_px = read_image_pixel_size(img_path)
    if w_px <= 0 or h_px <= 0:
        return max_w, max_h
    eff_max_h = portrait_max_h if (portrait_max_h is not None and h_px > w_px) else max_h
    aspect = w_px / float(h_px)
    w_in = max_w
    h_in = w_in / aspect
    if h_in > eff_max_h:
        h_in = eff_max_h
        w_in = h_in * aspect
    return round(w_in, 4), round(h_in, 4)
