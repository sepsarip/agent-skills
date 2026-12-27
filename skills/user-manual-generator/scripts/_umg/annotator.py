"""Shared annotation defaults and layout sidecar loader for Cairo and Pillow engines."""

from __future__ import annotations

import json
import os
import sys
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_CALLOUT_HEX = "#2563EB"
DEFAULT_CALLOUT_RGB: Tuple[int, int, int] = (37, 99, 235)
DEFAULT_CALLOUT_CAIRO: Tuple[float, float, float] = (0.145, 0.388, 0.922)


def load_layout_sidecar(image_path: str) -> Optional[Dict[str, Any]]:
    """Load <image>.layout.json if present; warn to stderr if malformed."""
    layout_file = f"{os.path.splitext(image_path)[0]}.layout.json"
    if not os.path.exists(layout_file):
        return None
    try:
        with open(layout_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
        print(
            f"[WARNING] Ignoring non-object layout sidecar '{layout_file}'.",
            file=sys.stderr,
        )
    except (OSError, json.JSONDecodeError, ValueError) as err:
        print(
            f"[WARNING] Ignoring malformed layout sidecar '{layout_file}': {err}",
            file=sys.stderr,
        )
    return None


def extract_layout_obstacles(layout_data: Optional[Dict[str, Any]]) -> List[Dict[str, float]]:
    """Convert layout sidecar text_rects into normalized obstacle dicts."""
    if not layout_data:
        return []
    out: List[Dict[str, float]] = []
    for r in layout_data.get("text_rects", []):
        if isinstance(r, dict) and all(k in r for k in ("x1", "y1", "x2", "y2")):
            out.append({
                "x1": float(r["x1"]),
                "y1": float(r["y1"]),
                "x2": float(r["x2"]),
                "y2": float(r["y2"]),
            })
    return out
