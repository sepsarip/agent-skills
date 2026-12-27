#!/usr/bin/env python3
"""
render_meeting.py - Compiles a validated meeting-report.md into a single-file
interactive HTML dashboard (meeting-report.html):
  - Clickable @[HH:MM:SS] / @[HH:MM:SS - HH:MM:SS] / @[HH:MM:SS -> HH:MM:SS] chips that
    seek a local recording (audio OR video), with an offset control for trimmed recordings.
  - Lifecycle badges ([ACTIVE], [OVERTURNED], [NEEDS-REVIEW]).
  - Live Mermaid diagrams (script loads from a CDN; offline the diagram source stays visible).
  - Exports: follow-up meeting .ics (real DTSTART/DTEND + 15 min buffer), tasks .ics, tasks .csv.
  - UI strings in English or Indonesian (--lang).
Python 3.8+, stdlib only.
"""

import argparse
import html
import json
import os
import re
import sys
from pathlib import Path

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from meeting_lib import split_row

TS_RE = re.compile(r"`?@\[(\d{2}:\d{2}:\d{2})(?:\s*(->|-|\u2192)\s*(\d{2}:\d{2}:\d{2}))?\]`?")
BADGE_RE = re.compile(r"`?\[(ACTIVE|OVERTURNED|NEEDS-REVIEW)\]`?")
LATEX = [(r"$\rightarrow$", "\u2192"), (r"$T_{\text{meeting}}$", "T<sub>meeting</sub>"),
         (r"$\pm$", "\u00b1"), (r"$\pm 3$", "\u00b13")]
ISO_RE = r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2})?"
BADGE_CLASS = {"ACTIVE": "active", "OVERTURNED": "overturned", "NEEDS-REVIEW": "review"}
OPEN, CLOSE = "\ue000", "\ue001"  # private-use sentinels for protected HTML snippets


def format_inline(text: str) -> str:
    """Markdown-ish inline formatting. Protected snippets (chips, badges) are stashed BEFORE
    escaping and restored after, so they can never be double-processed."""
    stash = []

    def keep(snippet: str) -> str:
        stash.append(snippet)
        return f"{OPEN}{len(stash) - 1}{CLOSE}"

    for latex, repl in LATEX:
        text = text.replace(latex, keep(repl))

    def chip(m):
        start, sep, end = m.group(1), m.group(2), m.group(3)
        label = start if not end else (f"{start} \u2192 {end}" if sep in ("->", "\u2192") else f"{start} \u2013 {end}")
        return keep(f'<span class="ts-chip" data-ts="{start}" title="Click to jump the recording to {start}">'
                    f'\U0001F3A7 @[{label}]</span>')

    text = TS_RE.sub(chip, text)
    text = BADGE_RE.sub(lambda m: keep(
        '<span class="badge badge-%s">[%s]</span>' % (BADGE_CLASS[m.group(1)], m.group(1))), text)

    out = html.escape(text)
    out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", out)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    return re.sub(f"{OPEN}(\\d+){CLOSE}", lambda m: stash[int(m.group(1))], out)


def compile_markdown_to_html(md_text: str) -> tuple:
    title = "Meeting Intelligence Report"
    out, state = [], {"ul": False, "ol": False, "table": False}
    in_code, code_lang, code_buf = False, "", []

    def close_blocks():
        if state["ul"]:
            out.append("</ul>")
        if state["ol"]:
            out.append("</ol>")
        if state["table"]:
            out.append("</tbody></table></div>")
        state.update(ul=False, ol=False, table=False)

    for line in md_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            close_blocks()
            if not in_code:
                in_code, code_lang, code_buf = True, stripped[3:].strip().lower(), []
            else:
                in_code = False
                raw_code = "\n".join(code_buf)
                if code_lang == "mermaid":
                    out.append(f'<div class="mermaid-box"><pre class="mermaid">{html.escape(raw_code)}</pre></div>')
                else:
                    out.append(f'<pre class="json-box"><code>{html.escape(raw_code)}</code></pre>')
            continue
        if in_code:
            code_buf.append(line)
            continue
        if not stripped or stripped == "---":
            close_blocks()
            continue
        if stripped.startswith("# "):
            close_blocks()
            title = re.sub(r"\$[^$]*\$", "", stripped[2:]).strip()
            out.append(f"<h1>{format_inline(stripped[2:].strip())}</h1>")
        elif stripped.startswith("## "):
            close_blocks()
            out.append(f"<h2>{format_inline(stripped[3:].strip())}</h2>")
        elif stripped.startswith("### "):
            close_blocks()
            out.append(f"<h3>{format_inline(stripped[4:].strip())}</h3>")
        elif stripped.startswith(("* ", "- ")):
            if state["table"] or state["ol"]:
                close_blocks()
            if not state["ul"]:
                out.append("<ul>")
                state["ul"] = True
            out.append(f"<li>{format_inline(stripped[2:].strip())}</li>")
        elif re.match(r"^\d+\.\s+", stripped):
            if state["table"] or state["ul"]:
                close_blocks()
            if not state["ol"]:
                out.append("<ol>")
                state["ol"] = True
            item_txt = re.sub(r"^\d+\.\s+", "", stripped)
            out.append(f"<li>{format_inline(item_txt)}</li>")
        elif stripped.startswith("|") and stripped.endswith("|") and len(stripped) > 1:
            if state["ul"] or state["ol"]:
                close_blocks()
            cells = split_row(stripped)
            if all(re.match(r"^:?-+:?$", c) for c in cells if c):
                continue
            if not state["table"]:
                out.append('<div class="table-wrap"><table><thead><tr>')
                out.extend(f"<th>{format_inline(c)}</th>" for c in cells)
                out.append("</tr></thead><tbody>")
                state["table"] = True
            else:
                out.append("<tr>" + "".join(f"<td>{format_inline(c)}</td>" for c in cells) + "</tr>")
        else:
            close_blocks()
            out.append(f"<p>{format_inline(stripped)}</p>")
    close_blocks()
    return title, "\n".join(out)


def extract_report_data(md_text: str, title: str) -> dict:
    """Pull the follow-up slot and the dispatch JSON out of the markdown for the export buttons."""
    data = {"title": title, "tasks": [], "followup": None}
    for block in re.findall(r"```json\s*(.*?)\s*```", md_text, flags=re.S):
        try:
            items = json.loads(block)
        except json.JSONDecodeError:
            continue
        if isinstance(items, list):
            data["tasks"] = [i for i in items if isinstance(i, dict)]
            break
    fu = {"title": None, "start": None, "end": None, "attendees": None, "agenda": []}
    in_agenda = False
    slot_re = re.compile(r"(%s)\s*(?:to|-|\u2192|->|sampai|hingga|s/d)\s*(%s)" % (ISO_RE, ISO_RE), re.I)
    for line in md_text.splitlines():
        plain = re.sub(r"[*`]", "", line).strip()
        # Labels are matched in English and Indonesian; the slot itself is found by its two ISO datetimes.
        if re.search(r"Follow-?Up Session|Sesi Tindak Lanjut|Rapat Lanjutan", plain, re.I) and ":" in plain:
            fu["title"] = re.split(r"\[ACTIVE\]|@\[", plain.split(":", 1)[1])[0].strip() or None
        m = slot_re.search(plain)
        if m and not fu["start"]:
            fu["start"], fu["end"] = m.group(1), m.group(2)
        if re.match(r"^-?\s*(Attendees|Peserta)\b", plain, re.I) and ":" in plain:
            fu["attendees"] = plain.split(":", 1)[1].strip()
        if re.search(r"Agenda", plain, re.I) and not plain.startswith("#"):
            in_agenda = True
            continue
        if in_agenda:
            am = re.match(r"^\d+\.\s+(.*)$", plain)
            if am:
                fu["agenda"].append(am.group(1).strip())
            elif plain.startswith("#") or plain == "---":
                in_agenda = False
    if fu["start"] and fu["end"]:
        fu["title"] = fu["title"] or title
        data["followup"] = fu
    return data


def find_template(explicit):
    here = Path(__file__).resolve().parent
    candidates = [Path(explicit)] if explicit else [here.parent / "assets" / "meeting-report-template.html",
                                                    here / "assets" / "meeting-report-template.html"]
    return next((c for c in candidates if c.exists()), None)


def main() -> int:
    ap = argparse.ArgumentParser(description="Render meeting-report.md into interactive HTML.")
    ap.add_argument("report_md", help="Input meeting-report.md path")
    ap.add_argument("--output", required=True, help="Output meeting-report.html path")
    ap.add_argument("--lang", choices=["en", "id"], default="en", help="UI language (default: en)")
    ap.add_argument("--media", help="Recording to link so chips work immediately (path or URL). "
                                    "A relative path from the HTML file is stored; keep the two together.")
    ap.add_argument("--offset", type=float, default=0, help="Seconds added when seeking (trimmed recordings)")
    ap.add_argument("--template", help="Custom HTML template (default: assets/meeting-report-template.html)")
    ap.add_argument("--mermaid-url", default="https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.min.js",
                    help="Mermaid script URL (pin/host your own for offline use)")
    args = ap.parse_args()

    md_path = Path(args.report_md)
    if not md_path.exists():
        print(f"Error: Input file '{md_path}' not found.", file=sys.stderr)
        return 1
    tpl_path = find_template(args.template)
    if not tpl_path:
        print("Error: HTML template not found (expected ../assets/meeting-report-template.html).", file=sys.stderr)
        return 1

    raw_md = md_path.read_text(encoding="utf-8", errors="replace")
    title, body_html = compile_markdown_to_html(raw_md)
    data = extract_report_data(raw_md, title)

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    media_attr = ""
    if args.media:
        if re.match(r"^https?://", args.media):
            src = args.media
        else:
            src = Path(os.path.relpath(Path(args.media).resolve(), out_path.resolve().parent)).as_posix()
            if not Path(args.media).exists():
                print(f"[WARN] media file '{args.media}' does not exist yet; link stored anyway.", file=sys.stderr)
        media_attr = f' src="{html.escape(src)}" preload="metadata"'

    values = {
        "LANG": args.lang,
        "REPORT_TITLE": html.escape(title),
        "REPORT_BODY_HTML": body_html,
        "MERMAID_CDN": html.escape(args.mermaid_url),
        "MEDIA_ATTR": media_attr,
        "INITIAL_OFFSET": f"{args.offset:g}",
        "REPORT_DATA_JSON": json.dumps(data, ensure_ascii=False).replace("<", "\\u003c").replace("&", "\\u0026"),
    }
    # Single pass: inserted content is never re-scanned for placeholders.
    rendered = re.sub(r"\{\{([A-Z_]+)\}\}", lambda m: values.get(m.group(1), m.group(0)),
                      tpl_path.read_text(encoding="utf-8", errors="replace"))
    out_path.write_text(rendered, encoding="utf-8")
    notes = []
    if not data["followup"]:
        notes.append("no ISO follow-up slot found in Section 5 -> follow-up .ics button will explain what is missing")
    print(f"[OK] Interactive dashboard rendered to: {out_path}  "
          f"(tasks for export: {len(data['tasks'])}{'; ' + '; '.join(notes) if notes else ''})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
