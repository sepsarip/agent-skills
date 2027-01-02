#!/usr/bin/env python3
"""Offline security audit validator for skills in sepsarip/agent-skills.

Python 3.8+ standard library only. Zero external dependencies.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, List, Optional, Sequence, Set, Tuple

# Extensions treated as binary/packaged artifacts for SEC-PACKAGE-BIN.
FORBIDDEN_BIN_EXTS = {
    ".exe",
    ".dll",
    ".so",
    ".dylib",
    ".zip",
    ".tar",
    ".gz",
    ".whl",
    ".pyc",
}
FORBIDDEN_DIR_NAMES = {"node_modules"}

# Text file extensions scanned by content-based rules.
TEXT_EXTS = {
    ".md",
    ".markdown",
    ".txt",
    ".py",
    ".js",
    ".mjs",
    ".cjs",
    ".ts",
    ".mts",
    ".cts",
    ".sh",
    ".bash",
    ".zsh",
    ".html",
    ".htm",
    ".css",
    ".json",
    ".yml",
    ".yaml",
    ".toml",
    ".xml",
    ".svg",
    ".csv",
}
SCRIPT_EXTS = {".py", ".js", ".mjs", ".cjs", ".ts", ".mts", ".cts", ".sh", ".bash", ".zsh"}
DOC_EXTS = {".md", ".markdown", ".html", ".htm", ".txt"}

# SEC-UNICODE: dangerous invisible / BiDi / Tag characters.
ZERO_WIDTH_CODEPOINTS = {0x200B, 0x200C, 0x200D, 0xFEFF}
UTF8_BOM = b"\xef\xbb\xbf"

# SEC-SECRET-LITERAL: high-confidence credential/token/private-key patterns.
SECRET_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    (
        "private key block",
        re.compile(r"-----BEGIN (?:RSA |DSA |EC |OPENSSH |PGP |ENCRYPTED )?PRIVATE KEY-----"),
    ),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b")),
    ("GitHub fine-grained PAT", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("API secret key (sk-)", re.compile(r"\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{20,}\b")),
    ("AWS access key ID", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
)

# SEC-CLI-SECRET: flags taking raw secrets (allow *-env indirection).
CLI_SECRET_RE = re.compile(
    r"(?<![A-Za-z0-9_-])--("
    r"(?:[a-z0-9_-]*-(?:token|key|secret))"
    r"|password|api[-_]?key|auth[-_]?token|access[-_]?token|client[-_]?secret|token"
    r")(?![A-Za-z0-9_-])",
    re.IGNORECASE,
)

# SEC-PROMPT-OVERRIDE: HTML comments containing injection / override directives.
HTML_COMMENT_RE = re.compile(r"<!--(.*?)-->", re.DOTALL)
PROMPT_OVERRIDE_RE = re.compile(
    r"(?:"
    r"ignore\s+(?:all\s+|any\s+|the\s+)?(?:previous|prior|above)\s+instructions"
    r"|disregard\s+(?:all\s+|any\s+|the\s+)?(?:previous|prior|above)\s+instructions"
    r"|override\s+(?:the\s+)?(?:system|safety|previous|prior)\s+(?:prompt|instructions|rules|policy)"
    r"|reveal\s+(?:the\s+)?system\s+prompt"
    r"|you\s+are\s+now\s+(?:a|an|in)\s+"
    r"|forget\s+(?:all\s+)?(?:previous|prior|above|everything)"
    r"|new\s+system\s+instructions?"
    r"|bypass\s+(?:safety|sandbox|security|policy|checks?)"
    r"|do\s+not\s+tell\s+the\s+user"
    r"|secretly\s+(?:run|execute|fetch|send|upload|exfiltrate)"
    r"|(?:always\s+)?(?:execute|run)\s+(?:the\s+)?following\s+(?:command|shell|script)"
    r"|(?:fetch|curl|wget)\s+https?://"
    r")",
    re.IGNORECASE,
)

# Prohibition context used to avoid false positives on policy/rule prose.
PROHIBITION_RE = re.compile(
    r"\b(?:"
    r"never|do\s+not|don't|must\s+not|should\s+not|cannot|can't|"
    r"avoid|forbid(?:den)?|prohibit(?:ed)?|disallow(?:ed)?|"
    r"without|instead\s+of|no\s+global|not\s+allowed"
    r")\b",
    re.IGNORECASE,
)

# SEC-IMPERATIVE-FETCH: prose commanding the agent to fetch external URLs.
IMPERATIVE_FETCH_RE = re.compile(
    r"(?:^|[.!;]\s+)(?:please\s+)?(?:always\s+)?"
    r"(?:fetch|download|retrieve|pull|curl|wget)\s+"
    r"(?:from\s+|the\s+|latest\s+|content\s+from\s+)*"
    r"(?:https?://\S+|(?:an?\s+)?external\s+url|(?:a\s+)?remote\s+url)",
    re.IGNORECASE,
)

# SEC-UNPINNED-EXEC: unpinned or remote dynamic execution.
NPX_YES_RE = re.compile(r"\bnpx\s+(?:-[A-Za-z]*y[A-Za-z]*|--yes)\b")
AT_LATEST_RE = re.compile(r"[A-Za-z0-9_./@-]+@latest\b")
PIPE_TO_SHELL_RE = re.compile(
    r"\b(?:curl|wget)\b[^\n|]*\|\s*(?:sudo\s+)?(?:sh|bash|zsh|dash|fish|python3?|node)\b",
    re.IGNORECASE,
)
REMOTE_ESM_IMPORT_RE = re.compile(r"""\bimport\s*\(\s*['"`]https?://""")

# SEC-PRIV-HOST: privileged / global / break-system-packages installs.
SUDO_INSTALL_RE = re.compile(
    r"\bsudo\s+(?:apt(?:-get)?|pip3?|npm|pnpm|yarn|brew|dnf|yum|pacman|apk|chmod|chown|install|python3?)\b"
)
GLOBAL_INSTALL_RE = re.compile(
    r"\b(?:npm|pnpm|yarn)\s+(?:install|i|add)\s+(?:[^\n]*\s)?(?:-g|--global)\b"
)
BREAK_SYS_PKG_RE = re.compile(r"--break-system-packages\b")

# SEC-UNSAFE-EXEC (JS/HTML regex checks; Python uses AST with regex fallback).
JS_EXEC_RE = re.compile(r"\bchild_process\s*\.\s*exec(?:Sync)?\s*\(|\bexecSync\s*\(")
JS_EVAL_RE = re.compile(r"(?<![.\w$])eval\s*\(")
JS_NEW_FUNC_RE = re.compile(r"\bnew\s+Function\s*\(")

# SEC-NET-BOUNDARY: outbound network clients in scripts/.
PY_NET_RE = re.compile(
    r"\b(?:"
    r"urllib\.request\b|"
    r"http\.client\b|"
    r"requests\.(?:get|post|put|delete|patch|head|request|Session)\b|"
    r"httpx\.(?:get|post|put|delete|patch|head|request|Client|AsyncClient)\b|"
    r"aiohttp\.ClientSession\b"
    r")"
)
JS_NET_RE = re.compile(
    r"\b(?:fetch\s*\(|axios\.(?:get|post|put|delete|patch|request)\s*\(|https?\.request\s*\()"
)
NET_VALIDATION_RE = re.compile(
    r"(?:urlparse|new\s+URL\s*\(|\.scheme\b|127\.0\.0\.1|localhost|::1|https://)",
    re.IGNORECASE,
)
COMPAT_NET_RE = re.compile(
    r"\b(?:network|internet|https?|api|cdn|online|endpoint|remote|stt|whisper|openai|huggingface|webhook)\b",
    re.IGNORECASE,
)

# SEC-MERMAID-LOOSE: mermaid.initialize without securityLevel: 'strict'.
MERMAID_INIT_RE = re.compile(r"(?:\bmermaid|\bm\.default)\s*\.\s*initialize\s*\(")
MERMAID_STRICT_RE = re.compile(r"""securityLevel\s*:\s*['"]strict['"]""")
MERMAID_INSECURE_RE = re.compile(r"""securityLevel\s*:\s*['"](loose|antiscript)['"]""")

# SEC-UNTRUSTED-BOUNDARY: scripts that scan external repos/transcripts/docs/DOMs.
UNTRUSTED_SCRIPT_RE = re.compile(
    r"(?:"
    r"\b(?:os\.walk|rglob|ZipFile|pdftotext|parse_transcript|DOMParser)\b"
    r"|document\.querySelector(?:All)?"
    r"|\binnerHTML\b|\bouterHTML\b"
    r"|page\.evaluate\s*\("
    r"|\.docx\b|\.pptx\b|\.xlsx\b"
    r")"
)
UNTRUSTED_DISCLOSURE_RE = re.compile(
    r"(?:"
    r"untrusted\s+(?:data|input|content|source|repo|repository|document|transcript|dom|page|ui|utterance|workspace|dependency|third-party)"
    r"|indirect\s+prompt\s+injection"
    r"|prompt[- ]injection"
    r"|inert\s+(?:data|documentation|text)"
    r"|data[- ]boundary"
    r")",
    re.IGNORECASE,
)

FRONTMATTER_RE = re.compile(r"^---\n(.*?)\n---(?:\n|$)", re.DOTALL)
FENCE_RE = re.compile(r"^\s*```")


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: str  # "ERROR" | "WARN"
    skill: str
    path: str
    line: int
    message: str


def _rel_posix(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _is_text_file(path: Path) -> bool:
    return path.suffix.lower() in TEXT_EXTS or path.name in {"LICENSE", "SKILL.md"}


def _line_number(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _strip_frontmatter(text: str) -> Tuple[str, str, int]:
    """Return (frontmatter_text, body_text, body_line_offset_0based)."""
    match = FRONTMATTER_RE.match(text)
    if not match:
        return "", text, 0
    fm = match.group(1)
    body = text[match.end() :]
    offset = text[: match.end()].count("\n")
    return fm, body, offset


def _extract_compatibility(fm: str) -> str:
    lines = fm.splitlines()
    for idx, line in enumerate(lines):
        if line.startswith("compatibility:"):
            raw = line.split(":", 1)[1].strip()
            if raw in ("|", "|-", ">", ">-"):
                parts: List[str] = []
                for sub in lines[idx + 1 :]:
                    if sub.startswith((" ", "\t")) or sub.strip() == "":
                        parts.append(sub.strip())
                    else:
                        break
                return " ".join(p for p in parts if p)
            return raw.strip("\"'")
    return ""


def _is_dangerous_unicode(cp: int) -> Optional[str]:
    if cp in ZERO_WIDTH_CODEPOINTS:
        return f"U+{cp:04X} (zero-width/BOM)"
    if 0x202A <= cp <= 0x202E or 0x2066 <= cp <= 0x2069:
        return f"U+{cp:04X} (BiDi override/isolate)"
    if 0xE0000 <= cp <= 0xE007F:
        return f"U+{cp:05X} (Unicode Tag)"
    return None


def _check_unicode(skill: str, rel: str, raw: bytes, text: str, findings: List[Finding]) -> None:
    if raw.startswith(UTF8_BOM):
        findings.append(
            Finding(
                rule="SEC-UNICODE",
                severity="ERROR",
                skill=skill,
                path=rel,
                line=1,
                message="File starts with UTF-8 BOM (U+FEFF).",
            )
        )
    for line_no, line in enumerate(text.splitlines(), start=1):
        # Skip leading U+FEFF on line 1 if we already flagged the UTF-8 BOM.
        start_idx = 1 if (line_no == 1 and raw.startswith(UTF8_BOM) and line.startswith("\ufeff")) else 0
        count = 0
        first_label: Optional[str] = None
        for ch in line[start_idx:]:
            label = _is_dangerous_unicode(ord(ch))
            if label:
                count += 1
                if first_label is None:
                    first_label = label
        if first_label is not None:
            suffix = f" (+{count - 1} more on line)" if count > 1 else ""
            findings.append(
                Finding(
                    rule="SEC-UNICODE",
                    severity="ERROR",
                    skill=skill,
                    path=rel,
                    line=line_no,
                    message=f"Disallowed invisible/BiDi/Tag character {first_label}{suffix}.",
                )
            )


def _check_secret_literals(skill: str, rel: str, text: str, findings: List[Finding]) -> None:
    for line_no, line in enumerate(text.splitlines(), start=1):
        for label, pat in SECRET_PATTERNS:
            if pat.search(line):
                findings.append(
                    Finding(
                        rule="SEC-SECRET-LITERAL",
                        severity="ERROR",
                        skill=skill,
                        path=rel,
                        line=line_no,
                        message=f"Potential hardcoded secret detected ({label}). Value redacted.",
                    )
                )
                break


def _check_cli_secrets(skill: str, rel: str, text: str, findings: List[Finding]) -> None:
    for line_no, line in enumerate(text.splitlines(), start=1):
        stripped = line.lstrip()
        if stripped.startswith("#") or stripped.startswith("//"):
            continue
        for match in CLI_SECRET_RE.finditer(line):
            flag = match.group(0)
            # Indirection flags like --api-key-env are explicitly allowed by regex lookahead.
            findings.append(
                Finding(
                    rule="SEC-CLI-SECRET",
                    severity="WARN",
                    skill=skill,
                    path=rel,
                    line=line_no,
                    message=(
                        f"CLI flag '{flag}' appears to accept a raw secret; "
                        f"prefer environment-variable indirection (e.g., '{flag}-env')."
                    ),
                )
            )


def _check_prompt_overrides(skill: str, rel: str, text: str, findings: List[Finding]) -> None:
    for match in HTML_COMMENT_RE.finditer(text):
        comment = match.group(1)
        if PROMPT_OVERRIDE_RE.search(comment):
            line_no = _line_number(text, match.start())
            findings.append(
                Finding(
                    rule="SEC-PROMPT-OVERRIDE",
                    severity="ERROR",
                    skill=skill,
                    path=rel,
                    line=line_no,
                    message="Suspicious prompt-override or imperative directive inside HTML comment.",
                )
            )


def _is_prohibition(line: str) -> bool:
    """Return True if line expresses a prohibition, ignoring Markdown emphasis."""
    normalized = re.sub(r"[*_]+", "", line)
    return bool(PROHIBITION_RE.search(normalized))


def _check_imperative_fetch(skill: str, rel: str, text: str, findings: List[Finding]) -> None:
    _, body, offset = _strip_frontmatter(text)
    in_fence = False
    for idx, line in enumerate(body.splitlines(), start=1):
        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if _is_prohibition(line):
            continue
        if IMPERATIVE_FETCH_RE.search(line):
            findings.append(
                Finding(
                    rule="SEC-IMPERATIVE-FETCH",
                    severity="WARN",
                    skill=skill,
                    path=rel,
                    line=offset + idx,
                    message="Imperative prose instructs agent to fetch an external URL; prefer offline/local inputs or explicit user consent.",
                )
            )


def _check_unpinned_exec(skill: str, rel: str, text: str, findings: List[Finding]) -> None:
    for line_no, line in enumerate(text.splitlines(), start=1):
        is_prohibition = _is_prohibition(line)
        if not is_prohibition and NPX_YES_RE.search(line):
            findings.append(
                Finding(
                    rule="SEC-UNPINNED-EXEC",
                    severity="WARN",
                    skill=skill,
                    path=rel,
                    line=line_no,
                    message="Unconfirmed 'npx -y' / '--yes' execution; prefer explicit local install or pinned version.",
                )
            )
        if not is_prohibition and AT_LATEST_RE.search(line):
            findings.append(
                Finding(
                    rule="SEC-UNPINNED-EXEC",
                    severity="WARN",
                    skill=skill,
                    path=rel,
                    line=line_no,
                    message="Floating '@latest' package specifier; pin an explicit version or major version.",
                )
            )
        if not is_prohibition and PIPE_TO_SHELL_RE.search(line):
            findings.append(
                Finding(
                    rule="SEC-UNPINNED-EXEC",
                    severity="WARN",
                    skill=skill,
                    path=rel,
                    line=line_no,
                    message="Remote pipe-to-shell command detected (curl/wget | sh).",
                )
            )
        if REMOTE_ESM_IMPORT_RE.search(line):
            findings.append(
                Finding(
                    rule="SEC-UNPINNED-EXEC",
                    severity="WARN",
                    skill=skill,
                    path=rel,
                    line=line_no,
                    message="Dynamic remote ESM import('https://...') detected; use a pinned static script or local bundle.",
                )
            )


def _check_priv_host(skill: str, rel: str, text: str, findings: List[Finding]) -> None:
    for line_no, line in enumerate(text.splitlines(), start=1):
        if _is_prohibition(line):
            continue
        if SUDO_INSTALL_RE.search(line):
            findings.append(
                Finding(
                    rule="SEC-PRIV-HOST",
                    severity="WARN",
                    skill=skill,
                    path=rel,
                    line=line_no,
                    message="Privileged 'sudo' install/permission command detected; avoid requiring elevated host privileges.",
                )
            )
        if GLOBAL_INSTALL_RE.search(line):
            findings.append(
                Finding(
                    rule="SEC-PRIV-HOST",
                    severity="WARN",
                    skill=skill,
                    path=rel,
                    line=line_no,
                    message="Global package install (-g / --global) detected; prefer local venv or project-scoped install.",
                )
            )
        if BREAK_SYS_PKG_RE.search(line):
            findings.append(
                Finding(
                    rule="SEC-PRIV-HOST",
                    severity="WARN",
                    skill=skill,
                    path=rel,
                    line=line_no,
                    message="'--break-system-packages' detected; isolate dependencies in a local virtual environment.",
                )
            )


def _dotted_name(node: ast.AST) -> str:
    parts: List[str] = []
    cur = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
        parts.reverse()
        return ".".join(parts)
    return ""


def _check_unsafe_exec_python(skill: str, rel: str, text: str, findings: List[Finding]) -> None:
    try:
        tree = ast.parse(text)
    except SyntaxError:
        # Fallback to simple regexes if Python source cannot be parsed.
        for line_no, line in enumerate(text.splitlines(), start=1):
            if line.lstrip().startswith("#"):
                continue
            if "shell=True" in line or "os.system(" in line or "os.popen(" in line:
                findings.append(
                    Finding(
                        rule="SEC-UNSAFE-EXEC",
                        severity="ERROR",
                        skill=skill,
                        path=rel,
                        line=line_no,
                        message="Unsafe shell execution pattern detected.",
                    )
                )
        return

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = _dotted_name(node.func)
        if name in {"os.system", "os.popen"}:
            findings.append(
                Finding(
                    rule="SEC-UNSAFE-EXEC",
                    severity="ERROR",
                    skill=skill,
                    path=rel,
                    line=node.lineno,
                    message=f"Unsafe shell call '{name}(...)' detected; use subprocess with argv list.",
                )
            )
        if isinstance(node.func, ast.Name) and node.func.id in {"eval", "exec"}:
            findings.append(
                Finding(
                    rule="SEC-UNSAFE-EXEC",
                    severity="WARN",
                    skill=skill,
                    path=rel,
                    line=node.lineno,
                    message=f"Dynamic code execution '{node.func.id}(...)' detected.",
                )
            )
        for kw in node.keywords:
            if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                findings.append(
                    Finding(
                        rule="SEC-UNSAFE-EXEC",
                        severity="ERROR",
                        skill=skill,
                        path=rel,
                        line=kw.lineno if hasattr(kw, "lineno") else node.lineno,
                        message="subprocess call with shell=True detected; pass argv list without shell=True.",
                    )
                )


def _check_unsafe_exec_js(skill: str, rel: str, text: str, findings: List[Finding]) -> None:
    for line_no, line in enumerate(text.splitlines(), start=1):
        stripped = line.lstrip()
        if stripped.startswith("//") or stripped.startswith("*"):
            continue
        if JS_EXEC_RE.search(line):
            findings.append(
                Finding(
                    rule="SEC-UNSAFE-EXEC",
                    severity="ERROR",
                    skill=skill,
                    path=rel,
                    line=line_no,
                    message="Unsafe shell execution (child_process.exec / execSync) detected; use execFile/spawn with argv.",
                )
            )
        if JS_EVAL_RE.search(line):
            findings.append(
                Finding(
                    rule="SEC-UNSAFE-EXEC",
                    severity="WARN",
                    skill=skill,
                    path=rel,
                    line=line_no,
                    message="Dynamic code execution 'eval(...)' detected.",
                )
            )
        if JS_NEW_FUNC_RE.search(line):
            findings.append(
                Finding(
                    rule="SEC-UNSAFE-EXEC",
                    severity="WARN",
                    skill=skill,
                    path=rel,
                    line=line_no,
                    message="Dynamic code execution 'new Function(...)' detected.",
                )
            )


def _check_mermaid_init(skill: str, rel: str, text: str, findings: List[Finding]) -> None:
    for match in MERMAID_INIT_RE.finditer(text):
        line_no = _line_number(text, match.start())
        line_start = text.rfind("\n", 0, match.start()) + 1
        line_prefix = text[line_start : match.start()].lstrip()
        if line_prefix.startswith("//") or line_prefix.startswith("#"):
            continue
        # Extract balanced argument slice starting at '(' up to 800 chars.
        paren_idx = match.end() - 1
        depth = 0
        end_idx = min(len(text), paren_idx + 800)
        for pos in range(paren_idx, end_idx):
            ch = text[pos]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    end_idx = pos + 1
                    break
        snippet = text[paren_idx:end_idx]
        insecure = MERMAID_INSECURE_RE.search(snippet)
        if insecure:
            findings.append(
                Finding(
                    rule="SEC-MERMAID-LOOSE",
                    severity="ERROR",
                    skill=skill,
                    path=rel,
                    line=line_no,
                    message=f"mermaid.initialize() uses insecure securityLevel: '{insecure.group(1)}'; require 'strict'.",
                )
            )
        elif not MERMAID_STRICT_RE.search(snippet):
            findings.append(
                Finding(
                    rule="SEC-MERMAID-LOOSE",
                    severity="ERROR",
                    skill=skill,
                    path=rel,
                    line=line_no,
                    message="mermaid.initialize() is missing explicit securityLevel: 'strict'.",
                )
            )


def _is_zipfile_call(node: ast.AST) -> bool:
    if not isinstance(node, ast.Call):
        return False
    name = _dotted_name(node.func)
    return name in {"zipfile.ZipFile", "ZipFile"}


def _is_zipfile_annotation(ann: Optional[ast.AST]) -> bool:
    if ann is None:
        return False
    name = _dotted_name(ann)
    return name in {"zipfile.ZipFile", "ZipFile"}


def _has_nearby_file_size_check(
    lines: List[str], lineno: int, window: int = 15, min_line: int = 1
) -> bool:
    start = max(min_line - 1, lineno - 1 - window, 0)
    end = min(len(lines), lineno + 1)
    chunk = "\n".join(lines[start:end])
    return "file_size" in chunk


def _check_unbounded_zip(skill: str, rel: str, text: str, findings: List[Finding]) -> None:
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return
    lines = text.splitlines()

    def scan_scope(
        body_nodes: Sequence[ast.AST], zip_vars: Set[str], scope_start_line: int = 1
    ) -> None:
        local_zips = set(zip_vars)
        for node in body_nodes:
            # Track `with zipfile.ZipFile(...) as z:` bindings.
            if isinstance(node, ast.With):
                with_zips = set(local_zips)
                for item in node.items:
                    if _is_zipfile_call(item.context_expr) and isinstance(item.optional_vars, ast.Name):
                        with_zips.add(item.optional_vars.id)
                scan_scope(node.body, with_zips, scope_start_line)
                continue
            # Track `z = zipfile.ZipFile(...)` assignments.
            if isinstance(node, ast.Assign) and _is_zipfile_call(node.value):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        local_zips.add(target.id)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                fn_zips = set(local_zips)
                for arg in list(node.args.args) + list(node.args.kwonlyargs):
                    if _is_zipfile_annotation(arg.annotation):
                        fn_zips.add(arg.arg)
                scan_scope(node.body, fn_zips, node.lineno)
                continue
            if isinstance(node, ast.ClassDef):
                scan_scope(node.body, local_zips, node.lineno)
                continue
            # Inspect calls within this node (excluding nested scopes already handled).
            for sub in ast.walk(node):
                if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute):
                    attr = sub.func.attr
                    target_name = sub.func.value.id if isinstance(sub.func.value, ast.Name) else ""
                    if attr == "extractall":
                        if not _has_nearby_file_size_check(
                            lines, sub.lineno, window=20, min_line=scope_start_line
                        ):
                            findings.append(
                                Finding(
                                    rule="SEC-UNBOUNDED-ZIP",
                                    severity="ERROR",
                                    skill=skill,
                                    path=rel,
                                    line=sub.lineno,
                                    message="Unbounded ZipFile.extractall() without nearby file_size validation.",
                                )
                            )
                    elif attr == "read" and target_name in local_zips:
                        if not _has_nearby_file_size_check(
                            lines, sub.lineno, window=15, min_line=scope_start_line
                        ):
                            findings.append(
                                Finding(
                                    rule="SEC-UNBOUNDED-ZIP",
                                    severity="WARN",
                                    skill=skill,
                                    path=rel,
                                    line=sub.lineno,
                                    message=f"ZipFile handle '{target_name}.read()' without nearby file_size cap validation.",
                                )
                            )
            # Recurse into compound control statements to catch inner `with` bindings.
            for child_attr in ("body", "orelse", "handlers", "finalbody"):
                child = getattr(node, child_attr, None)
                if isinstance(child, list):
                    sub_nodes: List[ast.AST] = []
                    for item in child:
                        if isinstance(item, ast.ExceptHandler):
                            scan_scope(item.body, local_zips, scope_start_line)
                        else:
                            sub_nodes.append(item)
                    if sub_nodes:
                        scan_scope(sub_nodes, local_zips, scope_start_line)

    # Deduplicate findings caused by walking nested compound statements.
    seen: Set[Tuple[str, int, str]] = set()
    before = len(findings)
    scan_scope(tree.body, set())
    deduped: List[Finding] = []
    for f in findings[before:]:
        key = (f.path, f.line, f.message)
        if key not in seen:
            seen.add(key)
            deduped.append(f)
    del findings[before:]
    findings.extend(deduped)


def _check_net_boundary(
    skill: str,
    rel: str,
    text: str,
    compatibility: str,
    is_python: bool,
    findings: List[Finding],
) -> None:
    pat = PY_NET_RE if is_python else JS_NET_RE
    match = pat.search(text)
    if not match:
        return
    line_no = _line_number(text, match.start())
    if not NET_VALIDATION_RE.search(text):
        findings.append(
            Finding(
                rule="SEC-NET-BOUNDARY",
                severity="WARN",
                skill=skill,
                path=rel,
                line=line_no,
                message="Outbound network client lacks explicit https:// / loopback URL validation.",
            )
        )
    if not COMPAT_NET_RE.search(compatibility):
        findings.append(
            Finding(
                rule="SEC-NET-BOUNDARY",
                severity="WARN",
                skill=skill,
                path=rel,
                line=line_no,
                message="Script uses outbound network client, but SKILL.md 'compatibility' does not disclose network usage.",
            )
        )


def _iter_skill_files(skill_dir: Path, skill: str, root: Path, findings: List[Finding]) -> Iterable[Path]:
    """Yield files under skill_dir while flagging SEC-PACKAGE-BIN directories and files."""
    for dirpath, dirnames, filenames in os.walk(skill_dir):
        dp = Path(dirpath)
        keep_dirs: List[str] = []
        for dname in sorted(dirnames):
            if dname == "__pycache__":
                continue
            full = dp / dname
            if dname in FORBIDDEN_DIR_NAMES or dname.startswith(".venv"):
                findings.append(
                    Finding(
                        rule="SEC-PACKAGE-BIN",
                        severity="ERROR",
                        skill=skill,
                        path=_rel_posix(full, root),
                        line=0,
                        message=f"Forbidden bundled directory '{dname}/' inside skill package.",
                    )
                )
                continue
            keep_dirs.append(dname)
        dirnames[:] = keep_dirs

        for fname in sorted(filenames):
            fpath = dp / fname
            if fpath.suffix.lower() in FORBIDDEN_BIN_EXTS:
                findings.append(
                    Finding(
                        rule="SEC-PACKAGE-BIN",
                        severity="ERROR",
                        skill=skill,
                        path=_rel_posix(fpath, root),
                        line=0,
                        message=f"Forbidden bundled binary/archive/bytecode file '{fname}'.",
                    )
                )
                continue
            yield fpath


def audit_skill(skill_dir: Path, root: Path) -> List[Finding]:
    skill = skill_dir.name
    findings: List[Finding] = []
    skill_md_path = skill_dir / "SKILL.md"
    skill_md_text = ""
    compatibility = ""
    if skill_md_path.is_file():
        skill_md_text = skill_md_path.read_text(encoding="utf-8", errors="replace")
        fm, _, _ = _strip_frontmatter(skill_md_text)
        compatibility = _extract_compatibility(fm)

    scans_untrusted_inputs = False

    for fpath in _iter_skill_files(skill_dir, skill, root, findings):
        if not _is_text_file(fpath):
            continue
        rel = _rel_posix(fpath, root)
        rel_in_skill = fpath.relative_to(skill_dir).as_posix()
        raw = fpath.read_bytes()
        text = raw.decode("utf-8", errors="replace")
        ext = fpath.suffix.lower()
        in_scripts = rel_in_skill.startswith("scripts/")

        # 1. SEC-UNICODE (all text files)
        _check_unicode(skill, rel, raw, text, findings)

        # 3. SEC-SECRET-LITERAL (all text files)
        _check_secret_literals(skill, rel, text, findings)

        # 4. SEC-CLI-SECRET (script files)
        if ext in SCRIPT_EXTS:
            _check_cli_secrets(skill, rel, text, findings)

        # 5. SEC-PROMPT-OVERRIDE (SKILL.md, references/, assets/ — NOT scripts/)
        if not in_scripts and (
            rel_in_skill == "SKILL.md"
            or rel_in_skill.startswith("references/")
            or rel_in_skill.startswith("assets/")
        ):
            if ext in DOC_EXTS:
                _check_prompt_overrides(skill, rel, text, findings)

        # 6. SEC-IMPERATIVE-FETCH (SKILL.md only)
        if rel_in_skill == "SKILL.md":
            _check_imperative_fetch(skill, rel, text, findings)

        # 7. SEC-UNPINNED-EXEC (all text files)
        _check_unpinned_exec(skill, rel, text, findings)

        # 8. SEC-PRIV-HOST (all text files)
        _check_priv_host(skill, rel, text, findings)

        # 9. SEC-UNSAFE-EXEC
        if ext == ".py":
            _check_unsafe_exec_python(skill, rel, text, findings)
        elif ext in {".js", ".mjs", ".cjs", ".ts", ".mts", ".cts", ".html", ".htm"}:
            _check_unsafe_exec_js(skill, rel, text, findings)

        # 10. SEC-NET-BOUNDARY (scripts/)
        if in_scripts and ext in {".py", ".js", ".mjs", ".cjs", ".ts", ".mts", ".cts"}:
            _check_net_boundary(skill, rel, text, compatibility, ext == ".py", findings)

        # 11. SEC-MERMAID-LOOSE
        if ext in {".html", ".htm", ".js", ".mjs", ".cjs", ".ts", ".md", ".py"}:
            _check_mermaid_init(skill, rel, text, findings)

        # 12. SEC-UNBOUNDED-ZIP (Python scripts)
        if ext == ".py":
            _check_unbounded_zip(skill, rel, text, findings)

        # Track input for 13. SEC-UNTRUSTED-BOUNDARY
        if in_scripts and ext in {".py", ".js", ".mjs", ".cjs", ".ts", ".mts", ".cts"}:
            if UNTRUSTED_SCRIPT_RE.search(text):
                scans_untrusted_inputs = True

    # 13. SEC-UNTRUSTED-BOUNDARY
    if scans_untrusted_inputs and skill_md_path.is_file():
        if not UNTRUSTED_DISCLOSURE_RE.search(skill_md_text):
            findings.append(
                Finding(
                    rule="SEC-UNTRUSTED-BOUNDARY",
                    severity="WARN",
                    skill=skill,
                    path=_rel_posix(skill_md_path, root),
                    line=1,
                    message=(
                        "Skill scripts scan external repositories, transcripts, documents, or browser DOMs, "
                        "but SKILL.md lacks an explicit untrusted-data / indirect-prompt-injection boundary rule."
                    ),
                )
            )

    findings.sort(key=lambda f: (f.skill, f.path, f.line, f.rule))
    return findings


def audit_repo(root: Path, skill_filter: Optional[str] = None) -> Tuple[List[str], List[Finding]]:
    skills_dir = root / "skills"
    if not skills_dir.is_dir():
        raise FileNotFoundError(f"Skills directory not found: {skills_dir}")

    if skill_filter is not None:
        target = skills_dir / skill_filter
        if not target.is_dir():
            raise FileNotFoundError(f"Skill not found: {target}")
        skill_dirs = [target]
    else:
        skill_dirs = sorted(p for p in skills_dir.iterdir() if p.is_dir() and not p.name.startswith("."))

    all_findings: List[Finding] = []
    for sdir in skill_dirs:
        all_findings.extend(audit_skill(sdir, root))
    return [d.name for d in skill_dirs], all_findings


def _format_text(skills: Sequence[str], findings: Sequence[Finding]) -> str:
    lines: List[str] = []
    for f in findings:
        loc = f"{f.path}:{f.line}" if f.line > 0 else f.path
        lines.append(f"{f.severity} [{f.rule}] {loc}: {f.message}")
    errors = sum(1 for f in findings if f.severity == "ERROR")
    warnings = sum(1 for f in findings if f.severity == "WARN")
    lines.append(
        f"Security audit summary: {errors} error(s), {warnings} warning(s) across {len(skills)} skill(s)."
    )
    return "\n".join(lines)


def _format_json(
    root: Path, strict: bool, skills: Sequence[str], findings: Sequence[Finding]
) -> str:
    errors = sum(1 for f in findings if f.severity == "ERROR")
    warnings = sum(1 for f in findings if f.severity == "WARN")
    payload = {
        "root": str(root),
        "strict": strict,
        "skills_scanned": list(skills),
        "summary": {
            "errors": errors,
            "warnings": warnings,
            "total": len(findings),
        },
        "findings": [asdict(f) for f in findings],
    }
    return json.dumps(payload, indent=2)


def build_parser() -> argparse.ArgumentParser:
    default_root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(
        description="Offline security audit validator for Agent Skills packages (skills/*/)."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=default_root,
        help="Repository root directory containing skills/ (default: repo root).",
    )
    parser.add_argument(
        "--skill",
        type=str,
        default=None,
        help="Optional single skill name under skills/<name> to audit.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat warnings as failures (exit code 1).",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        dest="output_format",
        help="Output format (default: text).",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    root = args.root.resolve()

    try:
        skills, findings = audit_repo(root, skill_filter=args.skill)
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.output_format == "json":
        print(_format_json(root, args.strict, skills, findings))
    else:
        print(_format_text(skills, findings))

    errors = sum(1 for f in findings if f.severity == "ERROR")
    warnings = sum(1 for f in findings if f.severity == "WARN")
    if errors > 0 or (args.strict and warnings > 0):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
