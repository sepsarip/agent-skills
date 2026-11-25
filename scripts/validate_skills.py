#!/usr/bin/env python3
"""Validate SKILL.md contracts and README links."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import List, Optional, Tuple

NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
FRONTMATTER_RE = re.compile(r"^---\n(.*?)\n---(?:\n|$)", re.DOTALL)
METADATA_VERSION_RE = re.compile(r'^\s+version:\s*"(\d+\.\d+\.\d+)"\s*$')
MAX_SKILL_LINES = 500
MAX_NAME_LEN = 64
MAX_DESC_LEN = 1024
ALLOWED_FRONTMATTER_KEYS = {
    "name",
    "description",
    "license",
    "compatibility",
    "metadata",
    "allowed-tools",
}


def strip_yaml_scalar(raw: str) -> str:
    """Strip unquoted inline YAML comments and surrounding quotes."""
    value = raw.strip()
    if not value:
        return ""
    if value[0] in ('"', "'"):
        quote = value[0]
        if len(value) >= 2 and value.endswith(quote):
            return value[1:-1]
        end_idx = value.find(quote, 1)
        if end_idx != -1:
            return value[1:end_idx]
        return value
    if " #" in value:
        value = value.split(" #", 1)[0].strip()
    return value


def extract_description(fm_lines: List[str]) -> str:
    """Extract single-line or YAML block-scalar description from frontmatter."""
    for idx, line in enumerate(fm_lines):
        m = re.match(r"^description:\s*(.*)$", line)
        if not m:
            continue
        raw = m.group(1).strip()
        if raw in ("|", "|-", ">", ">-"):
            parts: List[str] = []
            for sub in fm_lines[idx + 1 :]:
                if sub.strip() == "" or sub.startswith((" ", "\t")):
                    parts.append(sub.strip())
                else:
                    break
            return " ".join(p for p in parts if p).strip()
        return strip_yaml_scalar(raw)
    return ""


def extract_metadata_version(
    fm_lines: List[str],
) -> Tuple[Optional[str], Optional[str]]:
    """Return (version, error_reason) from the frontmatter metadata block."""
    in_metadata = False
    metadata_lines: List[str] = []
    for line in fm_lines:
        if re.match(r"^metadata:\s*(?:#.*)?$", line):
            in_metadata = True
            continue
        if in_metadata:
            if line.strip() == "" or line.startswith((" ", "\t")):
                metadata_lines.append(line)
            else:
                break

    if not in_metadata:
        return None, "missing 'metadata:' block in frontmatter"

    for line in metadata_lines:
        if re.match(r"^\s+version:", line):
            m = METADATA_VERSION_RE.match(line)
            if not m:
                return (
                    None,
                    'metadata.version must match `version: "X.Y.Z"`',
                )
            return m.group(1), None

    return None, "missing 'version' entry inside 'metadata:' block"


def validate_skill_file(
    skill_dir: Path, errors: List[str]
) -> Optional[Tuple[str, int]]:
    """Validate a single skills/<name>/SKILL.md file and return (version, lines)."""
    name = skill_dir.name
    skill_md = skill_dir / "SKILL.md"
    rel_path = f"skills/{name}/SKILL.md"

    if not skill_md.is_file():
        errors.append(f"{rel_path}: missing SKILL.md")
        return None

    content = skill_md.read_text(encoding="utf-8")
    lines = content.splitlines()
    if len(lines) >= MAX_SKILL_LINES:
        errors.append(
            f"{rel_path}: {len(lines)} lines exceeds progressive-disclosure budget (< {MAX_SKILL_LINES})"
        )

    fm_match = FRONTMATTER_RE.match(content)
    if not fm_match:
        errors.append(f"{rel_path}: missing or invalid YAML frontmatter block")
        return None

    fm = fm_match.group(1)
    fm_lines = fm.splitlines()

    name_match = re.search(r"^name:\s*(.+)$", fm, re.MULTILINE)
    if not name_match:
        errors.append(f"{rel_path}: missing frontmatter 'name'")
    else:
        fm_name = strip_yaml_scalar(name_match.group(1))
        if fm_name != name:
            errors.append(
                f"{rel_path}: frontmatter name {fm_name!r} != directory {name!r}"
            )
        if not NAME_RE.match(fm_name) or len(fm_name) > MAX_NAME_LEN:
            errors.append(f"{rel_path}: invalid skill name format {fm_name!r}")

    desc = extract_description(fm_lines)
    if not desc:
        errors.append(f"{rel_path}: missing frontmatter 'description'")
    elif len(desc) > MAX_DESC_LEN:
        errors.append(
            f"{rel_path}: description length {len(desc)} exceeds {MAX_DESC_LEN} chars"
        )

    if re.search(r"^version:", fm, re.MULTILINE):
        errors.append(
            f"{rel_path}: top-level 'version:' is forbidden; move it under 'metadata:'"
        )

    for line in fm_lines:
        key_match = re.match(r"^([A-Za-z0-9_-]+):", line)
        if key_match:
            key = key_match.group(1)
            if key != "version" and key not in ALLOWED_FRONTMATTER_KEYS:
                errors.append(f"{rel_path}: disallowed frontmatter key {key!r}")

    version, ver_err = extract_metadata_version(fm_lines)
    if ver_err:
        errors.append(f"{rel_path}: {ver_err}")
        return None

    return version, len(lines)


def validate_repo(root: Path) -> int:
    """Validate all skills and README synchronization."""
    errors: List[str] = []
    skills_dir = root / "skills"
    if not skills_dir.is_dir():
        print(f"[ERROR] {skills_dir}: skills directory not found", file=sys.stderr)
        return 1

    skill_dirs = sorted(
        p for p in skills_dir.iterdir() if p.is_dir() and not p.name.startswith(".")
    )

    for skill_dir in skill_dirs:
        err_before = len(errors)
        result = validate_skill_file(skill_dir, errors)
        if result is not None:
            version, line_count = result
            if len(errors) == err_before:
                print(f"[OK] {skill_dir.name}: v{version} ({line_count} lines)")

    readme_path = root / "README.md"
    if not readme_path.is_file():
        errors.append("README.md: file not found")
    else:
        readme_text = readme_path.read_text(encoding="utf-8")
        for skill_dir in skill_dirs:
            expected_ref = f"skills/{skill_dir.name}/SKILL.md"
            if expected_ref not in readme_text:
                errors.append(f"README.md: missing reference to '{expected_ref}'")

    if errors:
        for err in errors:
            print(f"[ERROR] {err}", file=sys.stderr)
        return 1

    print("[OK] All SKILL.md contracts and README.md are in sync")
    return 0


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Validate SKILL.md frontmatter and README links."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Repository root directory (defaults to parent of scripts/).",
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    """CLI entrypoint."""
    args = parse_args(argv)
    return validate_repo(args.root.resolve())


if __name__ == "__main__":
    sys.exit(main())
