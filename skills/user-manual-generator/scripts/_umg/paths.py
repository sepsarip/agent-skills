"""Workspace containment, asset resolution, Chromium discovery, and JSON IO."""

from __future__ import annotations

import json
import os
import shutil
import uuid
from typing import Any, Dict, Iterable, Optional


def validate_workspace_path(
    target_path: str,
    must_exist: bool = False,
    *,
    require_file: bool = False,
    allowed_exts: Optional[Iterable[str]] = None,
    allow_json: bool = False,
) -> str:
    """Verify target_path stays within the active workspace without mutating disk."""
    cwd = os.path.realpath(os.getcwd())
    real_target = os.path.realpath(target_path)
    try:
        inside = os.path.commonpath([cwd, real_target]) == cwd
    except ValueError:
        inside = False
    if not inside:
        raise ValueError(
            f"Security Error: Path '{target_path}' escapes the active workspace '{cwd}'."
        )
    if allowed_exts is not None:
        ext = os.path.splitext(real_target)[1].lower()
        allowed = {e.lower() for e in allowed_exts}
        if ext not in allowed and not (allow_json and target_path.endswith(".json")):
            raise ValueError(
                f"Validation Error: Unsupported extension '{ext}'. Allowed: {sorted(allowed)}"
            )
    if require_file and not os.path.isfile(real_target):
        raise FileNotFoundError(f"Input file not found: {real_target}")
    if must_exist and not os.path.exists(real_target):
        raise FileNotFoundError(f"File not found: {real_target}")
    return real_target


def resolve_spec_asset_path(
    raw_path: str,
    spec_dir: Optional[str] = None,
    out_dir: Optional[str] = None,
    must_exist: bool = False,
) -> str:
    """Resolve an asset path from manual_spec.json inside the active workspace.

    Checks the literal path first, then spec_dir / out_dir (including portable
    'assets/...' suffixes when a manual folder has been relocated).
    """
    if not raw_path:
        raise ValueError("Empty asset path.")

    primary = validate_workspace_path(raw_path, must_exist=False)
    if os.path.exists(primary):
        return primary

    norm = raw_path.replace("\\", "/")
    assets_idx = norm.find("assets/")
    suffix = norm[assets_idx:] if assets_idx >= 0 else None

    for base_dir in (spec_dir, out_dir):
        if not base_dir:
            continue
        for rel_cand in (raw_path, suffix):
            if not rel_cand:
                continue
            try:
                cand = validate_workspace_path(os.path.join(base_dir, rel_cand), must_exist=False)
                if os.path.exists(cand):
                    return cand
            except ValueError:
                continue

    if norm.startswith("assets/") and (spec_dir or out_dir):
        return validate_workspace_path(
            os.path.join(spec_dir or out_dir or ".", raw_path), must_exist=must_exist
        )
    return validate_workspace_path(raw_path, must_exist=must_exist)


def find_chromium_executable(playwright_obj: Any = None) -> Optional[str]:
    """Locate Playwright or system Chromium binary without triggering network downloads."""
    if playwright_obj is not None:
        try:
            exec_path = playwright_obj.chromium.executable_path
            if exec_path and os.path.isfile(exec_path):
                return exec_path
        except (AttributeError, OSError):
            pass

    cache_roots = [
        os.path.join(os.getcwd(), ".venv-manual", "ms-playwright"),
        os.path.expanduser("~/.cache/ms-playwright"),
    ]
    for root in cache_roots:
        if not os.path.isdir(root):
            continue
        for dirpath, _, filenames in os.walk(root):
            for cand_name in ("chrome", "chrome-headless-shell", "chromium"):
                if cand_name in filenames:
                    cand = os.path.join(dirpath, cand_name)
                    if os.access(cand, os.X_OK):
                        return cand

    for bin_name in ("chromium", "chromium-browser", "google-chrome", "microsoft-edge"):
        found = shutil.which(bin_name)
        if found:
            return found
    return None


def load_json_strict(path: str) -> Any:
    """Load JSON strictly, raising explicit errors on missing/corrupt files."""
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json_atomic(path: str, data: Any) -> None:
    """Write JSON atomically using a temporary file and os.replace."""
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    temp_path = f"{path}.tmp.{uuid.uuid4().hex}"
    with open(temp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(temp_path, path)
