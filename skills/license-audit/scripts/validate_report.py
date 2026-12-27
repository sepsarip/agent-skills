#!/usr/bin/env python3
"""validate_report.py - Validates LICENSE-AUDIT.md reports against schema and quality standards.

Checks required sections, inventory table structure, valid SPDX confidence ratings,
severity values, and absence of unreplaced template placeholders.
Uses Python 3 standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import List, Tuple

REQUIRED_SECTIONS = [
    "Summary",
    "Context and assumptions",
    "Coverage",
    "Inventory",
    "Findings",
    "Obligations",
    "Recommendations",
    "Unverified and limitations",
]

VALID_CONFIDENCE = {"verified", "declared", "unverified", "unknown"}
VALID_SEVERITY = {"blocker", "high", "medium", "low", "info"}
REQUIRED_INVENTORY_COLUMNS = [
    "component",
    "version",
    "type",
    "scope",
    "license",
    "confidence",
    "evidence",
]
TEMPLATE_PLACEHOLDER_RE = re.compile(
    r"\[(?:e\.g\.|TODO|INSERT|REPLACE|sample-|example-|Ready to ship\s*\||component-name|X|\d+\.\d+\.\d+|"
    r"Verified|Declared|Unverified|Unknown|Blocker|High|Medium|Low|Info)[^\]]*\]",
    re.IGNORECASE,
)


def _strip_code_and_comments(text: str) -> str:
    """Remove HTML comments and fenced code blocks before structural/placeholder checks."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    out: List[str] = []
    in_fence = False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence:
            out.append(line)
    return "\n".join(out)


def _split_row(line: str) -> List[str]:
    inner = line.strip()
    if inner.startswith("|"):
        inner = inner[1:]
    if inner.endswith("|") and not inner.endswith(r"\|"):
        inner = inner[:-1]
    return [c.strip().replace(r"\|", "|") for c in re.split(r"(?<!\\)\|", inner)]


def validate_report(report_path: Path) -> Tuple[bool, List[str], List[str]]:
    """Validate a Markdown license audit report against the schema."""
    errors: List[str] = []
    warnings: List[str] = []

    if not report_path.exists():
        return False, [f"Report file not found: {report_path}"], []

    try:
        raw_content = report_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        return False, [f"Failed to read report file: {e}"], []

    content = _strip_code_and_comments(raw_content)

    # 1. Check title
    title_m = re.search(r"^#\s+(.+)$", content, re.MULTILINE)
    if not title_m:
        errors.append("Missing H1 title (expected '# License Audit Report')")
    elif "license audit" not in title_m.group(1).lower():
        warnings.append(f"H1 title does not contain 'License Audit': {title_m.group(1)!r}")

    # 2. Check required H2 sections
    h2_sections = re.findall(r"^##\s+(.+)$", content, re.MULTILINE)
    normalized_h2 = [s.strip().lower() for s in h2_sections]

    for req in REQUIRED_SECTIONS:
        if req.lower() not in normalized_h2:
            errors.append(f"Missing required section: '## {req}'")

    last_idx = -1
    for req in REQUIRED_SECTIONS:
        req_lower = req.lower()
        if req_lower in normalized_h2:
            idx = normalized_h2.index(req_lower)
            if idx < last_idx:
                warnings.append(f"Section '## {req}' appears out of recommended canonical order.")
            last_idx = idx

    # 3. Check Inventory table columns and data rows
    inventory_m = re.search(r"^##\s+Inventory\s*\n(.*?)(?=\n##|\Z)", content, re.DOTALL | re.MULTILINE | re.IGNORECASE)
    if inventory_m:
        table_lines = [l.strip() for l in inventory_m.group(1).splitlines() if l.strip().startswith("|")]
        if len(table_lines) < 2:
            errors.append("Inventory section missing markdown table (expected header and rows).")
        else:
            header_cells = [c.lower() for c in _split_row(table_lines[0])]
            for req_col in REQUIRED_INVENTORY_COLUMNS:
                if not any(req_col in c for c in header_cells):
                    errors.append(f"Inventory table missing required column header: '{req_col}'")

            conf_idx = next((i for i, c in enumerate(header_cells) if "confidence" in c), -1)
            for row_num, row_line in enumerate(table_lines[2:], start=3):
                cells = _split_row(row_line)
                if len(cells) < len(header_cells):
                    warnings.append(f"Inventory table row {row_num} has fewer columns ({len(cells)}) than header ({len(header_cells)}).")
                if conf_idx != -1 and conf_idx < len(cells):
                    raw_cell = cells[conf_idx].strip()
                    if raw_cell.startswith("[") and raw_cell.endswith("]"):
                        errors.append(f"Inventory row {row_num}: Unreplaced template placeholder '{raw_cell}'.")
                    else:
                        raw_conf = raw_cell.strip("`*_").lower()
                        if raw_conf and raw_conf not in VALID_CONFIDENCE:
                            errors.append(
                                f"Inventory row {row_num}: Invalid confidence '{raw_cell}'. "
                                f"Must be one of: Verified, Declared, Unverified, Unknown."
                            )

    # 4. Check Findings table and severity ratings
    findings_m = re.search(r"^##\s+Findings\s*\n(.*?)(?=\n##|\Z)", content, re.DOTALL | re.MULTILINE | re.IGNORECASE)
    if findings_m:
        table_lines = [l.strip() for l in findings_m.group(1).splitlines() if l.strip().startswith("|")]
        if len(table_lines) >= 3:
            header_cells = [c.lower() for c in _split_row(table_lines[0])]
            sev_idx = next((i for i, c in enumerate(header_cells) if "severity" in c), -1)
            if sev_idx != -1:
                for row_num, row_line in enumerate(table_lines[2:], start=3):
                    cells = _split_row(row_line)
                    if sev_idx < len(cells):
                        raw_cell = cells[sev_idx].strip()
                        if raw_cell.startswith("[") and raw_cell.endswith("]"):
                            errors.append(f"Findings row {row_num}: Unreplaced template placeholder '{raw_cell}'.")
                        else:
                            raw_sev = raw_cell.strip("`*_").lower()
                            if raw_sev and raw_sev not in VALID_SEVERITY:
                                errors.append(
                                    f"Findings row {row_num}: Invalid severity '{raw_cell}'. "
                                    f"Must be one of: Blocker, High, Medium, Low, Info."
                                )

    # 5. Check for unreplaced template placeholders anywhere outside code/comments
    placeholder_matches = TEMPLATE_PLACEHOLDER_RE.findall(content)
    if placeholder_matches:
        errors.append(
            f"Found {len(placeholder_matches)} unreplaced template placeholder(s), e.g. {placeholder_matches[:3]}"
        )

    is_valid = len(errors) == 0
    return is_valid, errors, warnings


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Validate a LICENSE-AUDIT.md report against structure, schema, and confidence rules."
    )
    parser.add_argument(
        "report",
        nargs="?",
        default="LICENSE-AUDIT.md",
        help="Path to markdown report file (default: LICENSE-AUDIT.md).",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat warnings as errors.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit validation result as JSON.",
    )

    args = parser.parse_args()
    report_path = Path(args.report)

    if not report_path.exists():
        msg = f"Report file not found: {report_path}"
        if args.json:
            print(json.dumps({"valid": False, "errors": [msg], "warnings": []}, indent=2))
        else:
            print(f"[ERROR] {msg}", file=sys.stderr)
        sys.exit(2)

    is_valid, errors, warnings = validate_report(report_path)
    passed = is_valid and not (args.strict and warnings)

    if args.json:
        print(json.dumps({"valid": passed, "errors": errors, "warnings": warnings}, indent=2))
        sys.exit(0 if passed else 1)

    for w in warnings:
        print(f"[WARN] {w}", file=sys.stderr)
    if errors:
        for e in errors:
            print(f"[ERROR] {e}", file=sys.stderr)
    if not passed:
        print(f"\n[FAIL] Validation failed with {len(errors)} error(s) and {len(warnings)} warning(s).", file=sys.stderr)
        sys.exit(1)

    print(f"[OK] Report '{report_path}' successfully passed validation.")
    sys.exit(0)


if __name__ == "__main__":
    main()
