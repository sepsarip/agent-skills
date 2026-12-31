#!/usr/bin/env python3
"""Validate SKILL.md contracts, packaging hygiene, and README/docs/tests sync."""

from __future__ import annotations

import argparse
import functools
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
FRONTMATTER_RE = re.compile(r"^---\n(.*?)\n---(?:\n|$)", re.DOTALL)
METADATA_VERSION_RE = re.compile(r'^\s+version:\s*"(\d+\.\d+\.\d+)"\s*$')
MAX_SKILL_LINES = 500
MAX_NAME_LEN = 64
MAX_DESC_LEN = 1024
TOKEN_ENCODING = "cl100k_base"
WARN_DESC_TOKENS = 100
ERROR_DESC_TOKENS = 200
MAX_COMPAT_LEN = 500
TIKTOKEN_INSTALL_HINT = (
    "tiktoken is required to validate SKILL.md token budgets. "
    "Set up the repo venv: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt, "
    "then run with .venv/bin/python."
)
ALLOWED_FRONTMATTER_KEYS = {
    "name",
    "description",
    "license",
    "compatibility",
    "metadata",
    "allowed-tools",
}
ALLOWED_SKILL_ENTRIES = {"SKILL.md", "scripts", "references", "assets", "LICENSE", "__pycache__"}
REL_REF_RE = re.compile(
    r"(?<![\w/$<.{*-])((?:scripts|references|assets)/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*)"
)
README_ROW_RE = re.compile(
    r"^\|\s*\[`([^`]+)`\]\(skills/([^/]+)/SKILL\.md\)\s*\|\s*`([^`]+)`\s*\|[^|]*\|[^|]*\|\s*\[Guide\]\((docs/[^)]+)\)\s*\|"
)


@functools.lru_cache(maxsize=1)
def _get_encoding():
    """Return the cached tiktoken encoding; fail fast if tiktoken is unavailable."""
    try:
        import tiktoken
    except ImportError as exc:
        raise RuntimeError(TIKTOKEN_INSTALL_HINT) from exc
    return tiktoken.get_encoding(TOKEN_ENCODING)


def count_tokens(text: str) -> int:
    """Count ordinary tokens in text using the configured tiktoken encoding."""
    return len(_get_encoding().encode_ordinary(text))


def strip_yaml_scalar(raw: str) -> str:
    """Strip unquoted inline YAML comments and surrounding quotes (handling escapes)."""
    value = raw.strip()
    if not value:
        return ""
    if value[0] in ('"', "'"):
        quote = value[0]
        chars: List[str] = []
        i = 1
        while i < len(value):
            ch = value[i]
            if quote == '"' and ch == "\\" and i + 1 < len(value):
                chars.append(value[i + 1])
                i += 2
                continue
            if quote == "'" and ch == "'" and i + 1 < len(value) and value[i + 1] == "'":
                chars.append("'")
                i += 2
                continue
            if ch == quote:
                return "".join(chars)
            chars.append(ch)
            i += 1
        return value
    if " #" in value:
        value = value.split(" #", 1)[0].strip()
    return value


def extract_yaml_scalar(fm_lines: List[str], key: str) -> str:
    """Extract single-line, block scalar (|/>), or multi-line plain flow scalar."""
    pat = re.compile(rf"^{re.escape(key)}:\s*(.*)$")
    for idx, line in enumerate(fm_lines):
        m = pat.match(line)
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
        cont: List[str] = []
        if raw and raw[0] not in ('"', "'"):
            for sub in fm_lines[idx + 1 :]:
                if sub.startswith((" ", "\t")) and sub.strip():
                    cont.append(sub.strip())
                else:
                    break
        base = strip_yaml_scalar(raw)
        if cont:
            return f"{base} {' '.join(cont)}".strip()
        return base
    return ""


def extract_description(fm_lines: List[str]) -> str:
    """Extract description from frontmatter (backwards-compatible wrapper)."""
    return extract_yaml_scalar(fm_lines, "description")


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


def _check_skill_hygiene(skill_dir: Path, errors: List[str]) -> None:
    rel_dir = f"skills/{skill_dir.name}"
    for entry in sorted(skill_dir.iterdir()):
        if entry.name.startswith("."):
            continue
        if entry.name == "tests":
            errors.append(
                f"{rel_dir}/tests: tests must live under root tests/{skill_dir.name}/, not inside the skill package"
            )
        elif entry.name not in ALLOWED_SKILL_ENTRIES:
            errors.append(
                f"{rel_dir}/{entry.name}: unexpected top-level entry in runtime skill package"
            )


def _check_skill_references(
    skill_dir: Path, body: str, errors: List[str], warnings: List[str]
) -> None:
    rel_path = f"skills/{skill_dir.name}/SKILL.md"
    seen: set[str] = set()
    for match in REL_REF_RE.finditer(body):
        ref = match.group(1).rstrip(".,;:)")
        if ref in seen or "/" not in ref:
            continue
        seen.add(ref)
        # Skip workspace example paths like docs/manual_book/assets/...
        start = match.start(1)
        prefix = body[max(0, start - 20) : start]
        if prefix.endswith("manual_book/") or prefix.endswith("SKILL_DIR/"):
            continue
        # Skip generic placeholder or glob/template references
        base = ref.rsplit("/", 1)[-1]
        if base in ("foo.py", "example.py", "script.py"):
            continue
        if not (skill_dir / ref).exists():
            # Allow directory-level references ending with /
            if ref.endswith("/") and (skill_dir / ref.rstrip("/")).is_dir():
                continue
            errors.append(f"{rel_path}: broken bundled file reference '{ref}'")

    test_ref = f"tests/{skill_dir.name}"
    if test_ref in body:
        warnings.append(
            f"{rel_path}: references repo-only '{test_ref}' (not shipped in standalone skill installs)"
        )


def validate_skill_file(
    skill_dir: Path, errors: List[str], warnings: Optional[List[str]] = None
) -> Optional[Tuple[str, int, int]]:
    """Validate a single skills/<name>/SKILL.md file and return (version, lines, desc_tokens)."""
    warns = warnings if warnings is not None else []
    name = skill_dir.name
    skill_md = skill_dir / "SKILL.md"
    rel_path = f"skills/{name}/SKILL.md"

    _check_skill_hygiene(skill_dir, errors)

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
    body = content[fm_match.end() :]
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

    desc = extract_yaml_scalar(fm_lines, "description")
    desc_tokens = 0
    if not desc:
        errors.append(f"{rel_path}: missing frontmatter 'description'")
    else:
        if len(desc) > MAX_DESC_LEN:
            errors.append(
                f"{rel_path}: description length {len(desc)} exceeds {MAX_DESC_LEN} chars"
            )
        desc_tokens = count_tokens(desc)
        if desc_tokens > ERROR_DESC_TOKENS:
            errors.append(
                f"{rel_path}: description token count {desc_tokens} exceeds Level 1 ceiling "
                f"({ERROR_DESC_TOKENS} tokens, {TOKEN_ENCODING})"
            )
        elif desc_tokens > WARN_DESC_TOKENS:
            warns.append(
                f"{rel_path}: description token count {desc_tokens} exceeds target budget "
                f"({WARN_DESC_TOKENS} tokens, {TOKEN_ENCODING})"
            )

    compat = extract_yaml_scalar(fm_lines, "compatibility")
    if compat and len(compat) > MAX_COMPAT_LEN:
        errors.append(
            f"{rel_path}: compatibility length {len(compat)} exceeds {MAX_COMPAT_LEN} chars"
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

    _check_skill_references(skill_dir, body, errors, warns)
    return version, len(lines), desc_tokens


def _parse_readme_rows(readme_text: str) -> Dict[str, Tuple[str, str]]:
    """Return {skill_name: (version, docs_path)} parsed from README Available Skills table."""
    rows: Dict[str, Tuple[str, str]] = {}
    for line in readme_text.splitlines():
        m = README_ROW_RE.match(line.strip())
        if m:
            label, dir_name, version, doc_path = m.groups()
            if label == dir_name:
                rows[dir_name] = (version, doc_path)
    return rows


def _check_issue_templates(
    root: Path, skill_names: List[str], errors: List[str]
) -> None:
    """Verify issue form dropdowns include every published skill when templates exist."""
    template_dir = root / ".github" / "ISSUE_TEMPLATE"
    for filename in ("bug_report.yml", "feature_request.yml"):
        tmpl_path = template_dir / filename
        if not tmpl_path.is_file():
            continue
        lines = tmpl_path.read_text(encoding="utf-8").splitlines()
        for name in skill_names:
            pat = re.compile(rf"^\s*-\s*['\"]?{re.escape(name)}['\"]?\s*$")
            if not any(pat.match(line) for line in lines):
                errors.append(
                    f".github/ISSUE_TEMPLATE/{filename}: missing skill '{name}' in dropdown options"
                )


def validate_repo(root: Path, strict: bool = False) -> int:
    """Validate all skills, packaging hygiene, and README/docs/tests synchronization."""
    errors: List[str] = []
    warnings: List[str] = []
    skills_dir = root / "skills"
    if not skills_dir.is_dir():
        print(f"[ERROR] {skills_dir}: skills directory not found", file=sys.stderr)
        return 1

    skill_dirs = sorted(
        p for p in skills_dir.iterdir() if p.is_dir() and not p.name.startswith(".")
    )

    try:
        _get_encoding()
    except RuntimeError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    versions: Dict[str, str] = {}
    for skill_dir in skill_dirs:
        err_before = len(errors)
        result = validate_skill_file(skill_dir, errors, warnings)
        if result is not None:
            version, line_count, desc_tokens = result
            versions[skill_dir.name] = version
            if len(errors) == err_before:
                print(
                    f"[OK] {skill_dir.name}: v{version} "
                    f"({line_count} lines, {desc_tokens} desc tokens)"
                )

    readme_path = root / "README.md"
    if not readme_path.is_file():
        errors.append("README.md: file not found")
    else:
        readme_text = readme_path.read_text(encoding="utf-8")
        readme_rows = _parse_readme_rows(readme_text)
        for skill_dir in skill_dirs:
            name = skill_dir.name
            expected_ref = f"skills/{name}/SKILL.md"
            if expected_ref not in readme_text:
                errors.append(f"README.md: missing reference to '{expected_ref}'")
            if name not in readme_rows:
                errors.append(
                    f"README.md: missing Available Skills table row for '{name}'"
                )
            else:
                rm_ver, doc_rel = readme_rows[name]
                if name in versions and rm_ver != versions[name]:
                    errors.append(
                        f"README.md: version mismatch for '{name}' (README={rm_ver!r}, SKILL.md={versions[name]!r})"
                    )
                if not (root / doc_rel).is_file():
                    errors.append(f"README.md: missing guide file '{doc_rel}'")
            install_cmd = f"npx skills add sepsarip/agent-skills --skill {name}"
            if install_cmd not in readme_text:
                errors.append(f"README.md: missing install command '{install_cmd}'")
            test_dir = root / "tests" / name
            if not test_dir.is_dir() or not any(test_dir.iterdir()):
                errors.append(f"tests/{name}: missing root test directory for skill '{name}'")

    _check_issue_templates(root, [p.name for p in skill_dirs], errors)

    for warn in warnings:
        print(f"[WARN] {warn}", file=sys.stderr)

    if errors:
        for err in errors:
            print(f"[ERROR] {err}", file=sys.stderr)
        return 1

    if strict and warnings:
        print(f"[ERROR] --strict mode failed with {len(warnings)} warning(s)", file=sys.stderr)
        return 1

    print("[OK] All SKILL.md contracts and README.md are in sync")
    return 0


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Validate SKILL.md frontmatter, packaging hygiene, and README sync."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Repository root directory (defaults to parent of scripts/).",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat warnings (e.g., description budget > 100 tokens) as errors.",
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    """CLI entrypoint."""
    args = parse_args(argv)
    return validate_repo(args.root.resolve(), strict=args.strict)


if __name__ == "__main__":
    sys.exit(main())
