#!/usr/bin/env python3
"""
render_deck.py — compile a validated deck.md into a self-contained deliverable.

Formats
  --format html   (default) interactive single-file HTML deck: scaled 16:9 canvas, keyboard + swipe
                  navigation, overview grid, light/dark theme, print-to-PDF, speaker notes drawer.
                  No network access, no CDN: the only script is inline and pinned by a CSP hash.
  --format marp   cleaned Markdown for Marp CLI (PDF / PPTX export), see references/export.md

Modes
  --mode audit    (default) for the founder and for you: provenance badges, legend, speaker notes,
                  overflow warnings. Do not send this file to investors.
  --mode share    for investors: badges, legend, scaffolding and speaker notes are removed, [SOURCED]
                  references become a source footnote. Fails (exit 1) unless the deck passes
                  `validate_deck.py --mode share`, so an [ASSUMPTION] can never ship by accident.
                  Use --force to override.

Python 3.8+ standard library only.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import html
import os
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import deckkit as dk  # noqa: E402
import langdata as ld  # noqa: E402
import validate_deck as vd  # noqa: E402

PUA_OPEN, PUA_CLOSE = "\ue000", "\ue001"
BADGE_CLASS = {"VERIFIED": "b-verified", "SOURCED": "b-sourced", "BOTTOMS-UP": "b-bottomsup", "ASSUMPTION": "b-assumption"}
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
               ".webp": "image/webp", ".svg": "image/svg+xml"}
MAX_IMAGE_BYTES = 3 * 1024 * 1024
DEFAULT_FONT = "Inter, -apple-system, 'Segoe UI', Roboto, system-ui, sans-serif"
DEFAULT_ACCENT = ("#38bdf8", "#0369a1")


# ---------------------------------------------------------------------------
# Inline Markdown -> HTML
# ---------------------------------------------------------------------------
def _fmt_text(s: str) -> str:
    s = html.escape(s)
    s = re.sub(r"\[([^\]]+)\]\(((?:https?://|mailto:)[^)\s]+)\)",
               r'<a href="\2" target="_blank" rel="noopener noreferrer">\1</a>', s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w*])\*(?=\S)(.+?)(?<=\S)\*(?![\w*])", r"<em>\1</em>", s)
    return s


def render_inline(content: str, mode: str, ui: Dict, sources: List[str]) -> str:
    """Render raw line content (tags still inside). Tags become badges (audit) or vanish (share)."""
    content = dk.normalize_backtick_tags(content)
    found: List[Tuple[str, str]] = []

    def tag_repl(m: "re.Match[str]") -> str:
        name, status, _ = dk.classify_tag(m.group(1))
        if status == "text":
            return m.group(0)
        detail = (m.group(2) or "").strip()
        found.append((name, detail))
        if name == "SOURCED" and detail:
            sources.append(detail)
        return f"{PUA_OPEN}{len(found) - 1}{PUA_CLOSE}"

    s = dk.TAG_RE.sub(tag_repl, content)
    out = []
    for part in re.split(r"(`[^`]+`)", s):
        if len(part) > 1 and part.startswith("`") and part.endswith("`"):
            out.append("<code>" + html.escape(part[1:-1]) + "</code>")
        else:
            out.append(_fmt_text(part))
    result = "".join(out)

    def badge(m: "re.Match[str]") -> str:
        if mode == "share":
            return ""
        name, detail = found[int(m.group(1))]
        label = ui.get("tag_" + name, name)
        src = f'<span class="b-src">: {html.escape(detail)}</span>' if detail else ""
        return (f' <span class="badge {BADGE_CLASS.get(name, "b-assumption")}" title="{html.escape(detail, quote=True)}">'
                f'{html.escape(label)}{src}</span>')

    pattern = re.compile(r"\s*" + PUA_OPEN + r"(\d+)" + PUA_CLOSE)
    return pattern.sub(badge, result).strip()


# ---------------------------------------------------------------------------
# Images
# ---------------------------------------------------------------------------
def load_image(src: str, deck_dir: Optional[Path]) -> Optional[str]:
    if re.match(r"^data:image/(?:png|jpeg|gif|webp|svg\+xml);base64,", src):
        return src
    if re.match(r"(?i)^[a-z][a-z0-9+.-]*:", src):
        return None          # remote or odd schemes are blocked by the CSP anyway
    if deck_dir is None:
        return None
    base = deck_dir.resolve()
    path = (base / src).resolve()
    if os.path.commonpath([str(base), str(path)]) != str(base):
        return None
    mime = IMAGE_TYPES.get(path.suffix.lower())
    if not mime or not path.is_file() or path.stat().st_size > MAX_IMAGE_BYTES:
        return None
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")


# ---------------------------------------------------------------------------
# Slide -> HTML
# ---------------------------------------------------------------------------
def _row_cells(l: dk.Line) -> List[str]:
    return [c.strip() for c in l.content.strip().strip("|").split("|")]


def render_slide(slide: dk.Slide, total: int, mode: str, ui: Dict, deck_dir: Optional[Path],
                 notes: List[str]) -> str:
    sources: List[str] = []
    out: List[str] = []
    open_block: Optional[str] = None      # "ul" | "ol" | "quote" | "table"
    stats = "stats" in slide.classes

    def close() -> None:
        nonlocal open_block
        if open_block == "ul":
            out.append("</ul>")
        elif open_block == "ol":
            out.append("</ol>")
        elif open_block == "quote":
            out.append("</blockquote>")
        elif open_block == "table":
            out.append("</tbody></table>")
        open_block = None

    def inline(raw: str) -> str:
        return render_inline(raw, mode, ui, sources)

    for l in slide.lines:
        k = l.kind
        if k in ("h1", "h2", "h3"):
            close()
            tag = k
            if l.text == slide.heading and slide.label:
                out.append(f'<{tag}><span class="h-label">{html.escape(slide.label)}</span>'
                           f'{html.escape(slide.title)}</{tag}>')
            else:
                out.append(f"<{tag}>{html.escape(l.text)}</{tag}>")
        elif k in ("bullet", "ol"):
            want = "ul" if k == "bullet" else "ol"
            if open_block != want:
                close()
                cls = ' class="stats-grid"' if (stats and want == "ul") else ""
                out.append(f"<{want}{cls}>")
                open_block = want
            label, rest = dk.split_label(dk.normalize_backtick_tags(l.content))
            if stats and label:
                out.append(f'<li><span class="k">{html.escape(label)}</span><span class="v">{inline(rest)}</span></li>')
            else:
                out.append(f"<li>{inline(l.content)}</li>")
        elif k == "quote":
            if open_block != "quote":
                close()
                out.append("<blockquote>")
                open_block = "quote"
            else:
                out.append("<br>")
            out.append(inline(l.content))
        elif k in ("table_head", "table_row"):
            cells = _row_cells(l)
            if k == "table_head":
                close()
                out.append("<table><thead><tr>" + "".join(f"<th>{inline(c)}</th>" for c in cells)
                           + "</tr></thead><tbody>")
                open_block = "table"
            else:
                tds = "".join(f"<td>{inline(c)}</td>" for c in cells)
                out.append(f"<tr>{tds}</tr>")
        elif k == "flow":
            close()
            lanes = []
            for row in l.rows:
                steps = []
                for i, step in enumerate(row, start=1):
                    if i > 1:
                        steps.append('<div class="flow-arrow" aria-hidden="true"></div>')
                    steps.append(f'<div class="flow-step"><span class="flow-n">{i}</span>'
                                 f'<span>{html.escape(step)}</span></div>')
                lanes.append('<div class="flow-row">' + "".join(steps) + "</div>")
            out.append('<div class="flow">' + "".join(lanes) + "</div>")
        elif k == "image":
            close()
            data = load_image(l.src, deck_dir)
            alt = html.escape(l.text, quote=True)
            if data:
                cap = f"<figcaption>{html.escape(l.text)}</figcaption>" if l.text else ""
                out.append(f'<figure><img src="{data}" alt="{alt}">{cap}</figure>')
            else:
                out.append(f'<p><em>[image not available: {html.escape(l.src)}]</em></p>')
        elif k == "code":
            close()
            out.append(f"<pre>{html.escape(l.content)}</pre>")
        else:
            close()
            out.append(f"<p>{inline(l.content)}</p>")
    close()

    classes = ["slide"]
    if slide.role == "purpose":
        classes.append("slide--title")
    classes.extend(c for c in slide.classes if c not in classes)
    title = slide.title or slide.heading or ""
    label = f'{ui["slide"]} {slide.index} {ui["of"]} {total}: {title}'
    attrs = (f'class="{" ".join(classes)}" data-role="{html.escape(slide.role, quote=True)}" '
             f'data-title="{html.escape(title, quote=True)}" aria-label="{html.escape(label, quote=True)}"')
    if mode == "audit":
        attrs += f' data-notes="{html.escape(slide.notes, quote=True)}"'
    uniq = list(dict.fromkeys(sources))
    foot_src = (f'<span class="sources">{html.escape(ui["sources"])}: {html.escape("; ".join(uniq))}</span>'
                if mode == "share" and uniq else "")
    notes.append(slide.notes)
    return (f"<section {attrs}>\n<div class=\"slide-inner\">\n" + "\n".join(out) + "\n</div>\n"
            f'<div class="slide-foot">{foot_src}<span class="slide-no">{slide.index} / {total}</span></div>\n</section>')


# ---------------------------------------------------------------------------
# Page assembly
# ---------------------------------------------------------------------------
def _csp(script_text: str) -> str:
    digest = base64.b64encode(hashlib.sha256(script_text.encode("utf-8")).digest()).decode("ascii")
    policy = ("default-src 'none'; style-src 'unsafe-inline'; script-src 'sha256-" + digest + "'; "
              "img-src data:; font-src data:; base-uri 'none'; form-action 'none'")
    return f'<meta http-equiv="Content-Security-Policy" content="{policy}" />'


def render_html(deck: dk.Deck, mode: str = "audit", theme: str = "dark", accent: Optional[str] = None,
                font: Optional[str] = None, logo: Optional[Path] = None, notes_open: bool = False,
                csp: bool = True, template: Optional[Path] = None) -> str:
    if accent and not re.fullmatch(r"#[0-9a-fA-F]{6}", accent):
        raise ValueError("--accent must look like #38bdf8")
    if font and not re.fullmatch(r"[\w ,'\"\-]+", font):
        raise ValueError("--font may only contain letters, digits, spaces, commas, quotes and hyphens")
    if theme not in ("dark", "light", "auto"):
        raise ValueError("--theme must be dark, light or auto")
    ui = ld.UI[deck.lang]
    deck_dir = deck.path.parent if deck.path else None
    tpl_path = template or (dk.ASSETS_DIR / "deck-template.html")
    tpl = tpl_path.read_text(encoding="utf-8")

    notes: List[str] = []
    total = len(deck.slides)
    slides_html = "\n".join(render_slide(s, total, mode, ui, deck_dir, notes) for s in deck.slides)

    logo_html = ""
    if logo:
        mime = IMAGE_TYPES.get(logo.suffix.lower())
        if not mime or not logo.is_file() or logo.stat().st_size > 512 * 1024:
            raise ValueError("--logo must be an existing png/jpg/svg/webp/gif file under 512 KB")
        logo_html = f'<img src="data:{mime};base64,{base64.b64encode(logo.read_bytes()).decode("ascii")}" alt="">'

    audit = mode == "audit"
    legend = ""
    notes_button = ""
    notes_drawer = ""
    if audit:
        names = (("VERIFIED", "b-verified"), ("SOURCED", "b-sourced"), ("BOTTOMS-UP", "b-bottomsup"),
                 ("ASSUMPTION", "b-assumption"))
        legend = (f'<div class="legend" aria-label="{html.escape(ui["legend"], quote=True)}">'
                  + "".join(f'<span class="badge {c}">{html.escape(ui["tag_" + n])}</span>' for n, c in names)
                  + "</div>")
        notes_button = f'<button class="btn" id="btnNotes" type="button">{html.escape(ui["notes"])}</button>'
        notes_drawer = (f'<aside class="notes{" open" if notes_open else ""}" id="notesDrawer" '
                        f'aria-label="{html.escape(ui["notes_title"], quote=True)}">'
                        f'<div class="notes-title">{html.escape(ui["notes_title"])}</div>'
                        f'<div class="notes-content" id="notesContent"></div></aside>')

    script_match = re.search(r"<script>(.*?)</script>", tpl, re.S)
    csp_tag = _csp(script_match.group(1)) if (csp and script_match) else ""

    values = {
        "LANG": deck.lang,
        "THEME": theme,
        "TITLE": html.escape(deck.title),
        "CSP": csp_tag,
        "ACCENT_DARK": accent or DEFAULT_ACCENT[0],
        "ACCENT_LIGHT": accent or DEFAULT_ACCENT[1],
        "FONT": font or DEFAULT_FONT,
        "MODE": mode,
        "NO_NOTES": html.escape(ui["no_notes"], quote=True),
        "LOGO": logo_html,
        "LEGEND": legend,
        "NOTES_BUTTON": notes_button,
        "NOTES_DRAWER": notes_drawer,
        "SLIDES": slides_html,
        "HELP_ROWS": "".join(f"<dt>{html.escape(k)}</dt><dd>{html.escape(v)}</dd>" for k, v in ui["help_rows"]),
        "UI_PREV": html.escape(ui["prev"]), "UI_NEXT": html.escape(ui["next"]), "UI_GRID": html.escape(ui["grid"]),
        "UI_THEME": html.escape(ui["theme"]), "UI_FULLSCREEN": html.escape(ui["fullscreen"]),
        "UI_PRINT": html.escape(ui["print"]), "UI_HELP": html.escape(ui["help"], quote=True),
        "UI_CLOSE": html.escape(ui["close"]), "UI_HELP_TITLE": html.escape(ui["help_title"], quote=True),
        "UI_OVERFLOW": html.escape(ui["overflow"], quote=True),
    }

    def sub(m: "re.Match[str]") -> str:
        key = m.group(1)
        if key not in values:
            raise ValueError(f"template placeholder {{{{{key}}}}} is not provided by render_deck.py")
        return values[key]

    # single pass over the template: text that came from slides is never re-scanned for placeholders
    return re.sub(r"\{\{([A-Z_]+)\}\}", sub, tpl)


# ---------------------------------------------------------------------------
# Marp export
# ---------------------------------------------------------------------------
def export_marp(deck: dk.Deck, mode: str = "share", keep_notes: bool = False) -> str:
    raw_lines = deck.raw.lstrip("\ufeff").split("\n")
    front = "\n".join(raw_lines[: deck.body_start_line - 1]).rstrip() if deck.meta else ""
    out_slides: List[str] = []
    for s in deck.slides:
        sources: List[str] = []
        text = s.raw

        def comment(m: "re.Match[str]") -> str:
            kind, _key, val = dk.classify_comment(m.group(1))
            if kind == "directive":
                return m.group(0)
            if kind == "note" and (mode == "audit" or keep_notes):
                return f"<!-- {val} -->"
            return ""

        text = dk.COMMENT_RE.sub(comment, text)

        def flow(m: "re.Match[str]") -> str:
            lanes = dk.parse_flow(m.group(1))
            return "\n\n".join(" → ".join(f"**{step}**" for step in lane) for lane in lanes)

        text = re.sub(r"```(?:flow|mermaid)[ \t]*\n(.*?)```", flow, text, flags=re.S)
        text = re.sub(r"(?m)^(#{1,3}\s+)Slide\s*\d+\s*[—–\-:]\s*", r"\1", text)
        text = dk.normalize_backtick_tags(text)
        if mode == "share":
            def tag(m: "re.Match[str]") -> str:
                name, status, _ = dk.classify_tag(m.group(1))
                if status == "text":
                    return m.group(0)
                if name == "SOURCED" and (m.group(2) or "").strip():
                    sources.append(m.group(2).strip())
                return ""
            text = dk.TAG_RE.sub(tag, text)
            text = re.sub(r"[ \t]{2,}\|", " |", text)
        text = re.sub(r"[ \t]+$", "", text, flags=re.M).strip("\n")
        if mode == "share" and sources:
            ui = ld.UI[deck.lang]
            text += f"\n\n*{ui['sources']}: {'; '.join(dict.fromkeys(sources))}*"
        out_slides.append(text)
    body = "\n\n---\n\n".join(out_slides)
    return (front + "\n\n" if front else "") + body + "\n"


def export_notes(deck: dk.Deck) -> str:
    ui = ld.UI[deck.lang]
    total_words = sum(dk.count_words(s.notes) for s in deck.slides)
    lines = [f"# {deck.title}: {ui['notes_title']}", "",
             ui["notes_total"].format(n=f"{total_words / 150:.1f}"), ""]
    for s in deck.slides:
        secs = round(dk.count_words(s.notes) / 150 * 60)
        lines += [f"## {s.index}. {s.title or s.heading}", "", s.notes or f"({ui['no_notes']})", "",
                  "*" + ui["notes_secs"].format(n=secs) + "*", ""]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def main(argv: Optional[List[str]] = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="Render deck.md into an interactive HTML deck or cleaned Marp Markdown.")
    ap.add_argument("deck_md", help="Input Markdown file (deck.md)")
    ap.add_argument("--output", required=True, help="Output file (deck.html, or deck.share.md for --format marp)")
    ap.add_argument("--format", choices=["html", "marp"], default="html")
    ap.add_argument("--mode", choices=["audit", "share"], default="audit", help="share = investor-safe, validated")
    ap.add_argument("--lang", choices=["auto", "en", "id"], default="auto")
    ap.add_argument("--profile", default="standard", help="Profile used for the share-mode validation")
    ap.add_argument("--theme", choices=["dark", "light", "auto"], default="dark")
    ap.add_argument("--accent", help="Brand colour as #rrggbb")
    ap.add_argument("--font", help="CSS font stack, e.g. \"Georgia, serif\"")
    ap.add_argument("--logo", help="Logo image (png/jpg/svg/webp, under 512 KB) shown in the top bar")
    ap.add_argument("--template", help="Custom HTML template (same {{PLACEHOLDER}} contract)")
    ap.add_argument("--notes-open", action="store_true", help="Open the notes drawer at start (audit mode)")
    ap.add_argument("--keep-notes", action="store_true", help="Marp share export: keep speaker notes as comments")
    ap.add_argument("--export-notes", help="Also write the speaker script as Markdown to this path")
    ap.add_argument("--no-csp", action="store_true", help="Omit the Content-Security-Policy meta tag")
    ap.add_argument("--force", action="store_true", help="Share mode: render even if validation fails")
    args = ap.parse_args(argv)

    md_path = Path(args.deck_md)
    if not md_path.is_file():
        print(f"Error: input file '{md_path}' does not exist.", file=sys.stderr)
        return 2
    deck = dk.parse_deck(md_path, None if args.lang == "auto" else args.lang)
    if not deck.slides:
        print("Error: no slides found in the input.", file=sys.stderr)
        return 1

    try:
        profile = dk.load_profile(args.profile)
    except (ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    result = vd.validate(deck, profile, mode=args.mode)
    if args.mode == "share" and result["errors"] and not args.force:
        print(f"❌ Refusing to render share mode: {len(result['errors'])} validation error(s). "
              f"Fix them (see validate_deck.py --mode share) or pass --force.")
        for e in result["errors"][:12]:
            where = f"slide {e['slide']}" if e["slide"] else "deck"
            print(f"  ERROR {where} {e['code']}: {e['message']}")
        return 1

    try:
        if args.format == "html":
            doc = render_html(deck, mode=args.mode, theme=args.theme, accent=args.accent, font=args.font,
                              logo=Path(args.logo) if args.logo else None, notes_open=args.notes_open,
                              csp=not args.no_csp, template=Path(args.template) if args.template else None)
        else:
            doc = export_marp(deck, mode=args.mode, keep_notes=args.keep_notes)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    out = Path(args.output)
    _write(out, doc)
    if args.export_notes:
        _write(Path(args.export_notes), export_notes(deck))
    kind = "Interactive HTML deck" if args.format == "html" else "Marp Markdown"
    print(f"✅ {kind} rendered to: {out}  ({args.mode} mode, {len(deck.slides)} slides, lang {deck.lang})")
    if args.mode == "audit":
        if result["errors"]:
            print(f"⚠️  {len(result['errors'])} validation error(s) remain. Run validate_deck.py for details. "
                  "This audit file shows provenance badges and speaker notes: do not send it to investors.")
        else:
            print("ℹ️  Audit file: contains provenance badges and speaker notes. Use --mode share for investors.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
