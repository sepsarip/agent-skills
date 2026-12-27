#!/usr/bin/env python3
"""render_urs.py - compile a URS .md into ONE self-contained, interactive HTML file.

Usage:
  python render_urs.py URS.md out.html [--evidence evidence.json] [--force]

Refuses to render a document that fails validation (so "never skip the linter" is
enforced by code, not by prompt wording). --force renders anyway and stamps a
NOT VALIDATED banner on the page so a draft cannot be mistaken for a clean one.
All text is HTML-escaped; nothing in the markdown can inject markup or script.
"""
import argparse
import html
import json
import re
import sys
import textwrap
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import urs_lib  # noqa: E402

FENCE_OPEN = re.compile(r"^(\s*)(```|~~~)\s*([\w+-]*)")
LIST_RE = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
TABLE_SEP = re.compile(r"^\|?[\s:\-|]+\|?$")
AC_TEXT = re.compile(r"^\**AC-\d+\.\d+")

TOKEN = re.compile(
    r"(?P<prov>\[A(?P<pl>[012])\s*:\s*(?P<pt>[^\]]+)\])"
    r"|(?P<tbd>\[TBD[^\]]*\])"
    r"|(?P<cat>\[(?P<ct>(?i:happy|negative|boundary|state|edge))[^\]]*\])"
    r"|(?P<ev>\bE-\d{3}\b)"
    r"|(?P<kw>\b(?:SHALL|SHOULD|MAY|WILL)\b)"
    r"|(?P<ears>\b(?:WHEN|WHILE|IF|THEN|WHERE)\b)"
    r"|(?P<gk>\b(?:Given|When|Then|And|But)\b)")
PROV_NAMES = {"0": "Candidate", "1": "Inferred", "2": "Verified"}


def esc(s: str) -> str:
    return html.escape(s, quote=True)


# ------------------------------------------------------------------ inline
def inline(text: str, ev: dict, ac: bool = False) -> str:
    s = html.escape(text, quote=False)
    codes = []

    def stash(m):
        codes.append(m.group(1))
        return f"\x00{len(codes) - 1}\x00"

    s = re.sub(r"`([^`]+)`", stash, s)

    def link(m):
        label, url = m.group(1), m.group(2)
        if re.match(r"(?:https?://|mailto:|#)", url, re.I):
            return f'<a href="{url.replace(chr(34), "%22")}" rel="noopener noreferrer">{label}</a>'
        return label

    s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", s)

    def tok(m):
        if m.group("prov"):
            lv = m.group("pl")
            return (f'<span class="prov prov-a{lv}" title="{esc(m.group("pt").strip())}">'
                    f'A{lv} &middot; {PROV_NAMES[lv]}</span>')
        if m.group("tbd"):
            return f'<mark class="tbd">{m.group("tbd")}</mark>'
        if m.group("cat"):
            return f'<span class="cat cat-{m.group("ct").lower()}">{m.group("ct").capitalize()}</span>'
        if m.group("ev"):
            e = ev.get(m.group("ev"))
            title = f' title="{esc(e["file"] + ":" + str(e["line"]) + " - " + e["text"])}"' if e else ""
            return f'<span class="ev"{title}>{m.group("ev")}</span>'
        if m.group("kw"):
            return f'<strong class="kw">{m.group("kw")}</strong>'
        if m.group("ears"):
            return f'<span class="ears">{m.group("ears")}</span>'
        return f'<span class="gk">{m.group("gk")}</span>' if ac else m.group("gk")

    parts = re.split(r"(<[^>]+>)", s)
    s = "".join(p if p.startswith("<") and p.endswith(">") else TOKEN.sub(tok, p) for p in parts)
    return re.sub(r"\x00(\d+)\x00", lambda m: f"<code>{codes[int(m.group(1))]}</code>", s)


def code_block(lang: str, lines: list) -> str:
    body = html.escape(textwrap.dedent("\n".join(lines)).strip("\n"), quote=False)
    if lang in ("gherkin", "feature", ""):
        body = re.sub(r"(?m)^(\s*)(Given|When|Then|And|But)\b", r'\1<span class="gk">\2</span>', body)
    return f'<pre><code class="lang-{esc(lang)}">{body}</code></pre>'


# ------------------------------------------------------------------ blocks
class Ctx:
    def __init__(self, ev):
        self.ev, self.toc, self.slugs = ev, [], {}

    def slug(self, title):
        base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "section"
        n = self.slugs.get(base, 0)
        self.slugs[base] = n + 1
        return base if n == 0 else f"{base}-{n}"


def read_fence(lines, i, b):
    m = FENCE_OPEN.match(lines[i])
    marker, lang = m.group(2), m.group(3)
    i += 1
    buf = []
    while i < b and not lines[i].strip().startswith(marker):
        buf.append(lines[i])
        i += 1
    return lang, buf, min(i + 1, b)


def parse_list(doc, i, b):
    L, items, cur = doc.lines, [], None
    while i < b:
        ln = L[i]
        if doc.comment[i]:
            i += 1
            continue
        fo, lm = FENCE_OPEN.match(ln), LIST_RE.match(ln)
        if fo and cur is not None and fo.group(1):
            lang, buf, i = read_fence(L, i, b)
            cur["blocks"].append((lang, buf))
        elif lm:
            cur = {"indent": len(lm.group(1)), "ordered": lm.group(2)[0].isdigit(), "text": lm.group(3), "blocks": []}
            items.append(cur)
            i += 1
        elif not ln.strip():
            j = i + 1
            while j < b and not L[j].strip():
                j += 1
            if j < b and (LIST_RE.match(L[j]) or L[j].startswith("  ")):
                i = j
            else:
                break
        elif ln.startswith("  ") and cur is not None:
            cur["text"] += " " + ln.strip()
            i += 1
        else:
            break
    return items, i


def render_list(items, ctx):
    out, stack = [], []
    for it in items:
        tag = "ol" if it["ordered"] else "ul"
        while stack and it["indent"] < stack[-1][0]:
            out.append(f"</li></{stack.pop()[1]}>")
        if stack and it["indent"] == stack[-1][0]:
            out.append("</li>")
        else:
            out.append(f"<{tag}>")
            stack.append([it["indent"], tag])
        is_ac = bool(AC_TEXT.match(it["text"]))
        cm = urs_lib.CATEGORY_RE.search(it["text"]) if is_ac else None
        cls = f' class="ac ac-{cm.group(1).lower()}"' if is_ac and cm else (' class="ac"' if is_ac else "")
        out.append(f"<li{cls}>{inline(it['text'], ctx.ev, ac=is_ac)}")
        out.extend(code_block(lang, buf) for lang, buf in it["blocks"])
    while stack:
        out.append(f"</li></{stack.pop()[1]}>")
    return "".join(out)


def _split_row(line: str):
    inner = line.strip()
    if inner.startswith("|"):
        inner = inner[1:]
    if inner.endswith("|") and not inner.endswith(r"\|"):
        inner = inner[:-1]
    return [c.strip().replace(r"\|", "|") for c in re.split(r"(?<!\\)\|", inner)]


def render_table(rows, ctx):
    cells = [_split_row(r) for r in rows]
    head = None
    if len(cells) > 1 and TABLE_SEP.match(rows[1].strip()) and "-" in rows[1]:
        head, cells = cells[0], cells[2:]
    out = ['<div class="tablewrap"><table>']
    if head:
        out.append("<thead><tr>" + "".join(f"<th>{inline(c, ctx.ev)}</th>" for c in head) + "</tr></thead>")
    out.append("<tbody>" + "".join("<tr>" + "".join(f"<td>{inline(c, ctx.ev)}</td>" for c in r) + "</tr>"
                                    for r in cells) + "</tbody></table></div>")
    return "".join(out)


def starts_block(ln):
    s = ln.strip()
    return (not s or HEADING.match(ln) or FENCE_OPEN.match(ln) or LIST_RE.match(ln)
            or s.startswith("|") or s.startswith(">") or re.match(r"^(-{3,}|\*{3,})$", s))


def render_range(doc, a, b, ctx, skip_h1=True):
    L, out, i = doc.lines, [], a
    while i < b:
        ln = L[i]
        if doc.fm[i] or doc.comment[i] or not ln.strip():
            i += 1
            continue
        if FENCE_OPEN.match(ln):
            lang, buf, i = read_fence(L, i, b)
            out.append(code_block(lang, buf))
            continue
        hm = HEADING.match(ln)
        if hm:
            lvl, title = len(hm.group(1)), hm.group(2)
            i += 1
            if lvl == 1 and skip_h1:
                continue
            hid = ctx.slug(title)
            if lvl <= 3:
                ctx.toc.append((lvl, hid, re.sub(r"[*`]", "", title)))
            out.append(f'<h{lvl} id="{hid}">{inline(title, ctx.ev)}</h{lvl}>')
            continue
        if LIST_RE.match(ln):
            items, i = parse_list(doc, i, b)
            out.append(render_list(items, ctx))
            continue
        if ln.strip().startswith("|"):
            rows = []
            while i < b and L[i].strip().startswith("|"):
                rows.append(L[i])
                i += 1
            out.append(render_table(rows, ctx))
            continue
        if ln.strip().startswith(">"):
            buf = []
            while i < b and L[i].strip().startswith(">"):
                buf.append(L[i].strip().lstrip(">").strip())
                i += 1
            out.append(f"<blockquote>{inline(' '.join(buf), ctx.ev)}</blockquote>")
            continue
        if re.match(r"^(-{3,}|\*{3,})$", ln.strip()):
            out.append("<hr>")
            i += 1
            continue
        buf = []
        while i < b and not (buf and starts_block(L[i])) and not doc.comment[i]:
            buf.append(L[i].strip())
            i += 1
        text = " ".join(buf)
        cls = ' class="us"' if re.search(r"\bi want to\b|\bsaya ingin\b", re.sub(r"[*`]", "", text), re.I) else ""
        out.append(f"<p{cls}>{inline(text, ctx.ev)}</p>")
    return "\n".join(out)


def render_story(doc, st, ctx):
    ctx.toc.append((4, st.id, f"{st.id} {st.title}"))
    prov = f"A{st.prov_level}" if st.prov_level is not None else "none"
    badge = (f'<span class="prov prov-a{st.prov_level}" title="{esc(st.prov_label or "")}">'
             f'A{st.prov_level} &middot; {PROV_NAMES[str(st.prov_level)]}</span>') if st.prov_level is not None else ""
    tbd = ' <mark class="tbd">TBD</mark>' if st.has_tbd else ""
    search = esc(" ".join(doc.lines[st.start:st.end]).lower())
    body = render_range(doc, st.start + 1, st.end, ctx)
    return (f'<article class="req" id="{st.id}" data-kind="{st.kind}" data-prov="{prov}" '
            f'data-tbd="{int(st.has_tbd)}" data-search="{search}">'
            f'<header class="req-head" tabindex="0" role="button" aria-expanded="true">'
            f'<span class="rid">{st.id}</span><h4>{inline(st.title, ctx.ev)}</h4>{tbd}{badge}'
            f'<span class="chev" aria-hidden="true"></span></header>'
            f'<div class="req-body">{body}</div></article>')


def build_toc(entries):
    out = ["<ul>"]
    for lvl, hid, title in entries:
        out.append(f'<li class="l{lvl}"><a href="#{hid}">{esc(title)}</a></li>')
    return "".join(out) + "</ul>"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("md")
    ap.add_argument("out")
    ap.add_argument("--evidence", help="evidence JSON from scan_context.py (adds hover sources on E-### ids)")
    ap.add_argument("--force", action="store_true", help="render even if validation fails (adds a banner)")
    a = ap.parse_args()

    md_path, out_path = Path(a.md), Path(a.out)
    tpl_path = Path(__file__).resolve().parent.parent / "assets" / "urs-template.html"
    if not md_path.is_file():
        print(f"File not found: {md_path}", file=sys.stderr)
        return 2
    if not tpl_path.is_file():
        print(f"Template missing: {tpl_path}", file=sys.stderr)
        return 2

    ev, ev_ids = {}, None
    if a.evidence:
        try:
            data = json.loads(Path(a.evidence).read_text(encoding="utf-8"))
            ev = {e["id"]: e for e in data.get("evidence", [])}
            ev_ids = set(ev)
        except (OSError, ValueError, KeyError) as exc:
            print(f"Cannot read evidence file: {exc}", file=sys.stderr)
            return 2

    doc = urs_lib.parse_doc(md_path.read_text(encoding="utf-8", errors="replace"))
    issues = urs_lib.lint(doc, ev_ids)
    summary = urs_lib.summarize(doc, issues)
    banner = ""
    if summary["errors"]:
        if not a.force:
            print(f"Refusing to render: {summary['errors']} validation error(s). Run validate_urs.py, fix them, "
                  f"then retry (or pass --force for a stamped draft).", file=sys.stderr)
            return 1
        banner = (f'<div class="banner">NOT VALIDATED &mdash; {summary["errors"]} unresolved validation '
                  f'error(s). Draft only; do not circulate as a baseline.</div>')

    ctx = Ctx(ev)
    parts, cursor = [], 0
    for st in sorted(doc.stories, key=lambda s: s.start):
        parts.append(render_range(doc, cursor, st.start, ctx))
        parts.append(render_story(doc, st, ctx))
        cursor = st.end
    parts.append(render_range(doc, cursor, len(doc.lines), ctx))

    pr = summary["provenance"]
    cards = [("User stories", summary["user_stories"]), ("NFRs", summary["nfrs"]),
             ("Acceptance criteria", summary["acceptance_criteria"]), ("A2 verified", pr["A2"]),
             ("A1 inferred", pr["A1"]), ("A0 candidate", pr["A0"]), ("Decisions needed", len(summary["open_items"]))]
    stats = "".join(f'<div class="card"><b>{n}</b><span>{esc(t)}</span></div>' for t, n in cards)
    meta = doc.meta
    meta_html = " &middot; ".join(esc(f"{k}: {meta[k]}") for k in ("version", "status", "date") if meta.get(k))
    name = meta.get("project_name") or md_path.stem

    page = tpl_path.read_text(encoding="utf-8")
    for key, val in (("{{LANG}}", esc(meta.get("language", "en"))), ("{{PROJECT_NAME}}", esc(name)),
                     ("{{META}}", meta_html or esc(str(date.today()))), ("{{BANNER}}", banner),
                     ("{{STATS}}", stats), ("{{TOC}}", build_toc(ctx.toc))):
        page = page.replace(key, val)
    page = page.replace("{{CONTENT}}", "\n".join(parts))     # last, so document text can never be re-substituted

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(page, encoding="utf-8")
    print(f"Rendered {out_path} ({summary['user_stories']} stories, {summary['acceptance_criteria']} ACs"
          f"{', NOT VALIDATED' if banner else ''})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
