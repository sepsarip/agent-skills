"""Shared constants and helpers for meeting-to-action-plan scripts (stdlib only)."""

from __future__ import annotations

import re
from typing import List

WEEKDAYS_EN = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
WEEKDAYS_ID = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]


def hms_to_seconds(hms: str) -> int:
    """Convert HH:MM:SS string to integer seconds."""
    parts = [int(p) for p in hms.split(":")]
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


def split_row(line: str) -> List[str]:
    """Split a Markdown table row while preserving escaped pipes (\\|)."""
    inner = line.strip()[1:-1]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", inner)]
