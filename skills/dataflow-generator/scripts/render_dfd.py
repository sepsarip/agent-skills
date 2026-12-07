#!/usr/bin/env python3
"""
render_dfd.py - compile a validated DFD specification (Markdown + Mermaid) into a single,
self-contained interactive HTML dashboard using assets/dfd-template.html.

The renderer refuses to run on a specification that fails validate_dfd.py (override with
--force; the dashboard then carries a prominent NOT VALIDATED banner), and embeds the
validation verdict, warnings and [ASSUMPTION] count so the reader can see them.

Usage:
    python render_dfd.py <dfd.md> [<out.html>] [--urs URS.md|dir] [--force]

Features of the output: live Mermaid diagrams (falls back to readable source when offline),
sidebar TOC, text search, STRIDE category filter, [ASSUMPTION]-only filter, print/PDF export.
Python 3.8+, standard library only. Mermaid itself is loaded from a pinned CDN version.
"""
from __future__ import annotations

import argparse
import html
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_dfd import validate_text, split_cells  # noqa: E402

MATH = {r"\geq": "≥", r"\leq": "≤", r"\ge": "≥", r"\le": "≤", r"\to": "→", r"\pm": "±", r"\land": "∧"}
BADGE = re.compile(r"\$(PII|Credentials|Confidential|Internal|Public|Unencrypted)\b")
STRIDE_TOKENS = {"S": "S", "T": "T", "R": "R", "I": "I", "ID": "I", "D": "D", "DOS": "D", "E": "E", "EOP": "E"}


# ----------------------------------------------------------------------------- inline
def _demath(s: str) -> str:
    """Turn `$\\to$`, `$7 \\pm 2$` into glyphs. Only touches $...$ that contain a backslash command,
    so sensitivity labels such as `$Confidential, $PII` are left alone."""
    def repl(m: "re.Match[str]") -> str:
        inner = m.group(1)
        for k, v in MATH.items():
            inner = inner.replace(k, v)
        return re.sub(r"\\text\{([^}]*)\}", r"\1", inner).strip()
    return re.sub(r"\$([^$\n]*\\[A-Za-z]+[^$\n]*)\$", repl, s)


def _badges(s: str) -> str:
    s = BADGE.sub(lambda m: f'<span class="badge badge-{"pii" if m.group(1) in ("PII", "Credentials", "Unencrypted") else "conf"}">{m.group(0)}</span>', s)
    return s.replace("[ASSUMPTION]", '<span class="badge badge-assump">[ASSUMPTION]</span>')


def inline(text: str) -> str:
    t = _demath(html.escape(text, quote=False))
    codes: List[str] = []

    def stash(m: "re.Match[str]") -> str:
        codes.append(m.group(1))
        return f"\x00{len(codes) - 1}\x00"

    t = re.sub(r"`([^`]+)`", stash, t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+|#[\w-]+)\)", r'<a href="\2">\1</a>', t)
    t = _badges(t)
    return re.sub(r"\x00(\d+)\x00", lambda m: f"<code>{_badges(codes[int(m.group(1))])}</code>", t)


# ----------------------------------------------------------------------------- blocks
def _strip_comments(text: str) -> str:
    parts = re.split(r"(```.*?```)", text, flags=re.S)
    return "".join(p if p.startswith("```") else re.sub(r"<!--.*?-->", "", p, flags=re.S) for p in parts)


def _slug_id(n: int) -> str:
    return f"sec-{n}"


def md_to_html(md: str) -> Tuple[str, List[Tuple[int, str, str]]]:
    """Return (body_html, toc) where toc = [(level, id, text)] for h2/h3 headings."""
    md = _strip_comments(re.sub(r"^---\n.*?\n---\n", "", md.replace("\r\n", "\n"), count=1, flags=re.S))
    lines = md.split("\n")
    out: List[str] = []
    toc: List[Tuple[int, str, str]] = []
    i, para = 0, []

    def flush_para() -> None:
        nonlocal para
        if para:
            out.append("<p>" + inline(" ".join(para)) + "</p>")
            para = []

    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if s.startswith("```"):
            flush_para()
            lang = s[3:].strip().lower()
            j = i + 1
            buf = []
            while j < len(lines) and not lines[j].strip().startswith("```"):
                buf.append(lines[j])
                j += 1
            src = "\n".join(buf).strip("\n")
            out.append(f'<div class="mermaid">{html.escape(src, quote=False)}</div>' if lang == "mermaid"
                       else f"<pre><code>{html.escape(src, quote=False)}</code></pre>")
            i = j + 1
            continue
        if not s:
            flush_para()
            i += 1
            continue
        m = re.match(r"^(#{1,4})\s+(.*)$", s)
        if m:
            flush_para()
            lvl, txt = len(m.group(1)), m.group(2)
            hid = ""
            if lvl in (2, 3):
                hid = _slug_id(len(toc))
                toc.append((lvl, hid, re.sub(r"<[^>]+>", "", inline(txt))))
            out.append(f'<h{lvl}{f" id={chr(34)}{hid}{chr(34)}" if hid else ""}>{inline(txt)}</h{lvl}>')
            i += 1
            continue
        if re.match(r"^(-{3,}|\*{3,})$", s):
            flush_para()
            out.append("<hr>")
            i += 1
            continue
        if s.startswith("|") and s.endswith("|"):
            flush_para()
            block = []
            while i < len(lines) and lines[i].strip().startswith("|") and lines[i].strip().endswith("|"):
                block.append(lines[i].strip())
                i += 1
            out.append(_table(block))
            continue
        if s.startswith(">"):
            flush_para()
            quote = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quote.append(lines[i].strip().lstrip(">").strip())
                i += 1
            out.append("<blockquote>" + inline(" ".join(quote)) + "</blockquote>")
            continue
        lm = re.match(r"^([-*+]|\d+\.)\s+(.*)$", s)
        if lm:
            flush_para()
            ordered = lm.group(1)[0].isdigit()
            items = []
            while i < len(lines):
                mm = re.match(r"^([-*+]|\d+\.)\s+(.*)$", lines[i].strip())
                if not mm or mm.group(1)[0].isdigit() != ordered:
                    break
                task = re.match(r"^\[([ xX])\]\s+(.*)$", mm.group(2))
                if task:
                    box = '<input type="checkbox" disabled' + (" checked" if task.group(1) != " " else "") + "> "
                    items.append(f'<li class="task">{box}{inline(task.group(2))}</li>')
                else:
                    items.append(f"<li>{inline(mm.group(2))}</li>")
                i += 1
            tag = "ol" if ordered else "ul"
            out.append(f"<{tag}>" + "".join(items) + f"</{tag}>")
            continue
        para.append(s)
        i += 1
    flush_para()
    return "\n".join(out), toc


def _table(block: List[str]) -> str:
    rows = [split_raw(l) for l in block if not re.match(r"^\|[\s\-:|]+\|$", l)]
    if not rows:
        return ""
    head, body = rows[0], rows[1:]
    stride_col = next((k for k, h in enumerate(head) if "stride" in h.lower()), None)
    h = "<thead><tr>" + "".join(f"<th>{inline(c)}</th>" for c in head) + "</tr></thead>"
    trs = []
    for r in body:
        attr = ""
        if stride_col is not None and stride_col < len(r):
            cats = sorted({STRIDE_TOKENS[t] for t in (x.upper() for x in re.split(r"[^A-Za-z]+", r[stride_col])) if t in STRIDE_TOKENS})
            attr = f' data-stride="{" ".join(cats)}"'
        trs.append(f"<tr{attr}>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>")
    return f'<div class="table-wrap"><table>{h}<tbody>{"".join(trs)}</tbody></table></div>'


def split_raw(line: str) -> List[str]:
    """Like validate_dfd.split_cells but keeps backticks/asterisks (inline() formats them)."""
    return [c.replace("\\|", "|").strip() for c in re.split(r"(?<!\\)\|", line.strip()[1:-1])]


# ----------------------------------------------------------------------------- page parts
def front_matter(md: str) -> Dict[str, str]:
    m = re.match(r"^---\n(.*?)\n---\n", md.replace("\r\n", "\n"), re.S)
    out: Dict[str, str] = {}
    if m:
        for line in m.group(1).splitlines():
            k, _, v = line.partition(":")
            if k.strip() and v.strip():
                out[k.strip()] = v.strip().strip('"')
    return out


def meta_card(fm: Dict[str, str]) -> str:
    keys = [("document_id", "Document"), ("version", "Version"), ("date", "Date"), ("source_urs", "Source URS"), ("standard", "Standard")]
    items = "".join(f"<div><dt>{label}</dt><dd>{html.escape(fm[k])}</dd></div>" for k, label in keys if k in fm)
    return f'<dl class="meta">{items}</dl>' if items else ""


def validation_card(rep, forced: bool) -> str:
    s = rep.stats
    facts = (f"{s.get('level1_processes', 0)} processes · {s.get('data_stores', 0)} data stores · "
             f"{s.get('level1_flows', 0)} flows · {s.get('boundary_crossing_flows', 0)} boundary-crossing · "
             f"{s.get('assumptions', 0)} [ASSUMPTION] tags")
    if rep.errors:
        head = f"⛔ NOT VALIDATED - {len(rep.errors)} error(s) (rendered with --force)"
        cls = "fail"
    else:
        head = f"✅ Validated by validate_dfd.py - 0 errors, {len(rep.warnings)} warning(s)"
        cls = "pass"
    rows = "".join(f"<li><code>{html.escape(f.code)}</code> {html.escape(f.where)}: {html.escape(f.message)}</li>"
                   for f in rep.errors + rep.warnings)
    detail = f"<ul>{rows}</ul>" if rows else ""
    return (f'<details class="validation {cls}"{" open" if rep.errors else ""}><summary>{head}</summary>'
            f'<p class="facts">{_badges(html.escape(facts))}</p>{detail}</details>')


def render(md: str, urs: Optional[dict] = None, force: bool = False, shell: Optional[str] = None) -> Tuple[str, object]:
    rep = validate_text(md, urs)
    body, toc = md_to_html(md)
    fm = front_matter(md)
    name = fm.get("project_name", "DFD Specification")
    # insert the meta + validation cards right after the document title
    cards = meta_card(fm) + validation_card(rep, force and bool(rep.errors))
    body = re.sub(r"(</h1>)", r"\1\n" + cards.replace("\\", "\\\\"), body, count=1) if "</h1>" in body else cards + body
    toc_html = "".join(f'<a class="toc-{lvl}" href="#{hid}">{txt}</a>' for lvl, hid, txt in toc)
    if shell is None:
        shell = (Path(__file__).resolve().parent.parent / "assets" / "dfd-template.html").read_text(encoding="utf-8")
    values = {"PROJECT_NAME": html.escape(name), "TOC_HTML": toc_html, "HTML_CONTENT": body}
    return re.sub(r"\{\{(PROJECT_NAME|TOC_HTML|HTML_CONTENT)\}\}", lambda m: values[m.group(1)], shell), rep


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Render a validated DFD spec to an interactive HTML dashboard")
    ap.add_argument("dfd")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--urs", help="URS file/folder (adds coverage checks to the validation gate)")
    ap.add_argument("--force", action="store_true", help="render even if validation has errors")
    a = ap.parse_args(argv)
    src = Path(a.dfd)
    if not src.exists():
        print(f"File not found: {src}", file=sys.stderr)
        return 2
    out = Path(a.out) if a.out else src.with_suffix(".html")
    urs = None
    if a.urs:
        from parse_urs_context import parse_urs_path
        urs = parse_urs_path(Path(a.urs))
    page, rep = render(src.read_text(encoding="utf-8"), urs, a.force)
    if rep.errors and not a.force:
        print(f"❌ Not rendering: {len(rep.errors)} validation error(s). Run validate_dfd.py, fix them, then retry "
              f"(or pass --force to render a clearly-marked draft).", file=sys.stderr)
        for f in rep.errors[:10]:
            print(f"  [{f.code}] {f.where}: {f.message}", file=sys.stderr)
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print(f"✅ Rendered interactive DFD dashboard: {out} ({len(rep.warnings)} warning(s))")
    return 0


if __name__ == "__main__":
    sys.exit(main())
