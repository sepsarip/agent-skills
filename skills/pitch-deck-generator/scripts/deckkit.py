#!/usr/bin/env python3
"""
deckkit.py — shared parsing and helper library for pitch-deck-generator.

Used by validate_deck.py, render_deck.py and scan_context.py so that all three
agree on what a deck *is*. Python 3.8+ standard library only.

Deck format (Marp-compatible Markdown):
  - optional YAML front matter (title, lang, ...)
  - slides separated by lines containing only ---
  - each slide has a heading:   ## Problem: Mid-market shippers lose 3% to bad invoices
      * the text before the first colon is the slide *label* and decides its role
      * the text after it is the *action title* (the investor-skim headline)
  - bullets / tables / blockquotes / a ```flow block (Input -> Engine -> Output)
  - provenance tags on claims:  [VERIFIED: source]  [SOURCED: name year]
                                [BOTTOMS-UP]  [ASSUMPTION]
  - speaker notes as a plain HTML comment:  <!-- what you say out loud -->
    (legacy  <!-- _notes: ... -->  is accepted)
  - Marp directive comments such as  <!-- _class: lead -->  are not notes
"""

from __future__ import annotations

import difflib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import langdata

SKILL_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = SKILL_DIR / "assets"

TAGS = ("VERIFIED", "SOURCED", "BOTTOMS-UP", "ASSUMPTION")
LEGACY_TAGS = {"FOUNDER-INPUT": "ASSUMPTION"}

# ---------------------------------------------------------------------------
# Regexes
# ---------------------------------------------------------------------------
TAG_RE = re.compile(r"\[([A-Z][A-Z-]{3,})(?::\s*([^\]]*?))?\s*\](?!\()")
BACKTICK_TAG_RE = re.compile(r"`(\[[A-Z][A-Z-]{3,}(?::[^\]`]*)?\])`")
COMMENT_RE = re.compile(r"<!--(.*?)-->", re.S)
DIRECTIVE_RE = re.compile(
    r"^\s*_?(class|backgroundColor|backgroundImage|backgroundPosition|backgroundRepeat|backgroundSize|"
    r"color|header|footer|paginate|theme|style|size|lang|transition|math|headingDivider)\s*:\s*(.*?)\s*$",
    re.S | re.I,
)
NOTES_PREFIX_RE = re.compile(r"^\s*_?notes?\s*:\s*", re.I)
PLACEHOLDER_RE = re.compile(r"\{\{[^}\n]+\}\}")
URL_RE = re.compile(r"https?://\S+")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
WORD_RE = re.compile(r"\w[\w'’\-]*", re.UNICODE)
NUM_TOKEN_RE = re.compile(r"(?<![A-Za-z\d\-])\d[\d.,]*")
LABEL_RE = re.compile(r"^\*\*(?P<label>[^*]{1,60}?)(?:\s*[:：]\s*\*\*|\*\*\s*[:：])\s*(?P<rest>.*)$")
HEADING_LABEL_RE = re.compile(
    r"^(?P<prefix>Slide\s*\d+\s*[—–\-:]\s*)?(?P<label>[^:：]{2,40}?)\s*[:：]\s*(?P<title>\S.*)$", re.I
)
IMAGE_RE = re.compile(r"^!\[(?P<alt>[^\]]*)\]\((?P<src>[^)\s]+)(?:\s+\"[^\"]*\")?\)\s*$")
TABLE_SEP_CELL_RE = re.compile(r":?-{2,}:?")

AMOUNT_RE = re.compile(
    r"(?P<cur>(?i:us\$|usd|idr|rp\.?)|[$€£])?\s*(?P<num>\d[\d.,]*)\s*"
    r"(?P<unit>(?i:miliar|milyar|triliun|juta|ribu|million|billion|trillion|thousand|bn|mn|jt|rb)|[kKmMbBtT])?"
    r"(?![A-Za-z\d])"
)


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------
@dataclass
class Tag:
    name: str          # canonical name for ok/legacy tags, raw name for unknown ones
    detail: str        # text after the colon, e.g. "founder brief"
    raw: str           # exact source text, e.g. "[VERIFIED: founder brief]"
    status: str        # "ok" | "legacy" | "unknown"
    suggestion: str = ""


@dataclass
class Line:
    kind: str                          # h1 h2 h3 bullet ol quote para table_head table_row image code flow
    lineno: int
    raw: str                           # the full source line
    content: str = ""                  # raw content after the list/quote marker (tags still inside)
    label: str = ""                    # bold label, e.g. "Pain" from "**Pain**: ..."
    text: str = ""                     # visible text without label and tags, markdown stripped
    tags: List[Tag] = field(default_factory=list)
    cells: List[str] = field(default_factory=list)   # table rows: cleaned cell text
    src: str = ""                      # images: path
    rows: List[List[str]] = field(default_factory=list)  # flow blocks: lanes of steps

    @property
    def full(self) -> str:
        return f"{self.label}: {self.text}" if self.label else self.text


@dataclass
class Table:
    head: Line
    rows: List[Line] = field(default_factory=list)


@dataclass
class Slide:
    index: int                         # 1-based position in the deck
    start_line: int
    raw: str
    classes: List[str]
    notes: str
    lines: List[Line]
    tables: List[Table]
    flow: List[List[str]]
    heading: str = ""                  # primary heading (first ##, else #, else ###)
    heading_level: int = 0
    h1: str = ""
    h2: str = ""
    label: str = ""                    # text before the first colon of the heading
    title: str = ""                    # action title
    role: str = "custom"
    legacy_prefix: bool = False

    def tags(self) -> List[Tag]:
        out: List[Tag] = []
        for ln in self.lines:
            out.extend(ln.tags)
        return out

    def body_lines(self) -> List[Line]:
        return [l for l in self.lines if l.kind in ("bullet", "ol", "quote", "para")]

    def visible_text(self) -> str:
        parts = [self.h1, self.h2]
        for l in self.lines:
            if l.kind in ("bullet", "ol", "quote", "para"):
                parts.append(l.full)
            elif l.kind in ("table_head", "table_row"):
                parts.append(" | ".join(l.cells))
            elif l.kind == "flow":
                parts.extend(" -> ".join(r) for r in l.rows)
        return "\n".join(p for p in parts if p)


@dataclass
class Deck:
    path: Optional[Path]
    raw: str
    meta: Dict[str, str]
    slides: List[Slide]
    lang: str
    lang_source: str                   # "frontmatter" | "cli" | "auto"
    body_start_line: int = 1

    @property
    def title(self) -> str:
        t = self.meta.get("title", "").strip().strip("\"'")
        if t:
            return t
        if self.slides and self.slides[0].h1:
            return self.slides[0].h1
        return "Pitch deck"

    def by_role(self, role: str) -> List[Slide]:
        return [s for s in self.slides if s.role == role]


# ---------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------
def plain(s: str) -> str:
    """Strip light Markdown (bold, italics, code, links, images) to plain text."""
    s = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"(\*\*|__)(.+?)\1", r"\2", s)
    s = re.sub(r"(?<![\w*])\*(?=\S)(.+?)(?<=\S)\*(?![\w*])", r"\1", s)
    s = s.replace("`", "")
    return re.sub(r"\s+", " ", s).strip()


def classify_tag(name: str) -> Tuple[str, str, str]:
    """Return (canonical, status, suggestion). status 'text' means: not a tag at all."""
    if name in TAGS:
        return name, "ok", ""
    if name in LEGACY_TAGS:
        return LEGACY_TAGS[name], "legacy", ""
    close = difflib.get_close_matches(name, list(TAGS) + list(LEGACY_TAGS), n=1, cutoff=0.75)
    if close:
        return name, "unknown", close[0]
    return name, "text", ""


def normalize_backtick_tags(s: str) -> str:
    return BACKTICK_TAG_RE.sub(r"\1", s)


def extract_tags(s: str) -> Tuple[str, List[Tag]]:
    """Return (text with tags removed, tags). Bracketed ALL-CAPS words that are not tags stay in the text."""
    tags: List[Tag] = []

    def repl(m: "re.Match[str]") -> str:
        name, status, suggestion = classify_tag(m.group(1))
        if status == "text":
            return m.group(0)
        tags.append(Tag(name=name, detail=(m.group(2) or "").strip(), raw=m.group(0),
                        status=status, suggestion=suggestion))
        return ""

    clean = TAG_RE.sub(repl, s)
    return re.sub(r"\s+", " ", clean).strip(), tags


def split_label(content: str) -> Tuple[str, str]:
    m = LABEL_RE.match(content.strip())
    if m:
        return m.group("label").strip(), m.group("rest").strip()
    return "", content.strip()


def count_words(s: str) -> int:
    s = URL_RE.sub(" ", s)
    s = EMAIL_RE.sub(" ", s)
    return len(WORD_RE.findall(s))


def number_tokens(s: str) -> List[str]:
    """Numbers a reader would see as a claim. Digits glued to letters (GPT-4, B2B, Q3) are ignored."""
    s = URL_RE.sub(" ", s)
    s = EMAIL_RE.sub(" ", s)
    return [t.rstrip(".,") for t in NUM_TOKEN_RE.findall(s) if t.rstrip(".,")]


def detect_language(text: str) -> str:
    words = re.findall(r"[a-zA-Z]+", text.lower())
    scores = {lang: sum(1 for w in words if w in langdata.STOPWORDS[lang]) for lang in langdata.SUPPORTED_LANGS}
    if scores["id"] > scores["en"] * 1.1 and scores["id"] >= 3:
        return "id"
    return "en"


# ---------------------------------------------------------------------------
# Numbers and money (English and Indonesian formats)
# ---------------------------------------------------------------------------
@dataclass
class Amount:
    value: float
    cur: str            # "USD" | "IDR" | "EUR" | "GBP" | ""
    start: int
    end: int
    raw: str


def norm_number(s: str, lang: str) -> Optional[float]:
    """Parse '1,200' / '1.200' / '21,6' / '4.2' according to the deck language."""
    s = s.rstrip(".,")
    if not s:
        return None
    thousands = "." if lang == "id" else ","
    has_dot, has_com = "." in s, "," in s
    dec: Optional[str]
    if has_dot and has_com:
        dec = "." if s.rfind(".") > s.rfind(",") else ","
    elif has_dot or has_com:
        sep = "." if has_dot else ","
        if s.count(sep) > 1:
            dec = None
        else:
            after = len(s) - s.index(sep) - 1
            dec = None if (after == 3 and sep == thousands) else sep
    else:
        dec = None
    if dec is None:
        digits = re.sub(r"[.,]", "", s)
    else:
        whole, _, frac = s.rpartition(dec)
        digits = re.sub(r"[.,]", "", whole) + "." + frac
    try:
        return float(digits)
    except ValueError:
        return None


def unit_mult(unit: str, lang: str) -> float:
    if not unit:
        return 1.0
    words = {"thousand": 1e3, "ribu": 1e3, "rb": 1e3, "million": 1e6, "juta": 1e6, "jt": 1e6, "mn": 1e6,
             "billion": 1e9, "bn": 1e9, "miliar": 1e9, "milyar": 1e9, "trillion": 1e12, "triliun": 1e12}
    if unit.lower() in words:
        return words[unit.lower()]
    if unit in ("k", "K"):
        return 1e3
    if unit == "M":
        return 1e9 if lang == "id" else 1e6   # Indonesian "Rp 2,4 M" = 2.4 miliar
    if unit == "m":
        return 1e6
    if unit in ("b", "B"):
        return 1e9
    if unit in ("t", "T"):
        return 1e12
    return 1.0


def _cur_code(raw: str) -> str:
    r = (raw or "").lower().replace(".", "").strip()
    return {"$": "USD", "us$": "USD", "usd": "USD", "rp": "IDR", "idr": "IDR", "€": "EUR", "£": "GBP"}.get(r, "")


def find_amounts(text: str, lang: str) -> List[Amount]:
    out: List[Amount] = []
    for m in AMOUNT_RE.finditer(text):
        v = norm_number(m.group("num"), lang)
        if v is None:
            continue
        out.append(Amount(value=v * unit_mult(m.group("unit") or "", lang), cur=_cur_code(m.group("cur") or ""),
                          start=m.start(), end=m.end(), raw=m.group(0).strip()))
    return out


def first_amount(text: str, lang: str) -> Optional[Amount]:
    a = find_amounts(text, lang)
    return a[0] if a else None


def is_money(a: Amount, text: str) -> bool:
    """A currency symbol, or a magnitude word such as 'miliar' / 'M'."""
    if a.cur:
        return True
    return bool(re.search(r"(?i:miliar|milyar|triliun|juta|million|billion|trillion|jt)|[kKMBT]$", a.raw))


def eval_formula(text: str, lang: str) -> Optional[float]:
    """Multiply the factors of '14,000 × $30k' (also 'x' or '*'). None if it cannot be read."""
    text = re.split(r"[=≈]", text)[0]
    parts = [p for p in re.split(r"\s*(?:×|✕|\*)\s*|\s[xX]\s", text) if p.strip()]
    if len(parts) < 2:
        return None
    total = 1.0
    for p in parts:
        a = first_amount(p, lang)
        if a is None:
            return None
        total *= a.value
    return total


def to_usd(a: Amount, lang: str, fx_idr_per_usd: float) -> float:
    cur = a.cur or ("IDR" if lang == "id" else "USD")
    if cur == "IDR":
        return a.value / fx_idr_per_usd
    return a.value


def fmt_money(v: float) -> str:
    for div, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "k")):
        if abs(v) >= div:
            return f"{v / div:.3g}{suffix}"
    return f"{v:.4g}"


# ---------------------------------------------------------------------------
# Flow diagrams: ```flow  Input -> Engine -> Output ```  (legacy mermaid chains are converted)
# ---------------------------------------------------------------------------
_ARROW_RE = re.compile(r"\s*(?:-->|->|=>|→|➜|➡️?)\s*")
_NODE_RE = re.compile(r'^(?P<id>[A-Za-z][A-Za-z0-9_]*)\s*[\[\(\{]{1,2}\s*"?(?P<label>.*?)"?\s*[\]\)\}]{1,2}$')


def parse_flow(src: str) -> List[List[str]]:
    labels: Dict[str, str] = {}
    lanes: List[List[str]] = []
    edges: List[Tuple[str, str]] = []
    for ln in src.splitlines():
        ln = ln.strip()
        if not ln or ln.startswith("%%") or re.match(r"(?i)^(flowchart|graph)\b", ln):
            continue
        ids: List[str] = []
        for part in _ARROW_RE.split(ln):
            part = part.strip()
            if not part:
                continue
            m = _NODE_RE.match(part)
            if m:
                nid, lab = m.group("id"), plain(m.group("label"))
                labels[nid] = lab
            else:
                nid, lab = part, plain(part)
                labels.setdefault(nid, lab)
            ids.append(nid)
        lanes.append(ids)
        edges.extend(zip(ids, ids[1:]))
    # A single linear chain spread over several mermaid lines is merged into one lane.
    if len(lanes) > 1 and edges:
        out_deg: Dict[str, int] = {}
        in_deg: Dict[str, int] = {}
        for a, b in edges:
            out_deg[a] = out_deg.get(a, 0) + 1
            in_deg[b] = in_deg.get(b, 0) + 1
        nodes = {n for lane in lanes for n in lane}
        starts = [n for n in nodes if in_deg.get(n, 0) == 0]
        if len(starts) == 1 and all(v == 1 for v in out_deg.values()) and all(v == 1 for v in in_deg.values()):
            nxt = dict(edges)
            chain, cur = [starts[0]], starts[0]
            while cur in nxt and len(chain) <= len(nodes):
                cur = nxt[cur]
                chain.append(cur)
            lanes = [chain]
    rows = [[re.sub(r"^\d+\.\s*", "", labels[i]) for i in lane] for lane in lanes]
    return [r for r in rows if r]


# ---------------------------------------------------------------------------
# Roles
# ---------------------------------------------------------------------------
def _norm_label(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s&/-]", " ", s.lower())).strip()


_ALIAS_INDEX: Dict[str, str] = {}
for _role, _per_lang in langdata.ROLE_ALIASES.items():
    for _aliases in _per_lang.values():
        for _a in _aliases:
            _ALIAS_INDEX.setdefault(_norm_label(_a), _role)


def role_for_label(label: str) -> str:
    n = _norm_label(label)
    if n in _ALIAS_INDEX:
        return _ALIAS_INDEX[n]
    for part in re.split(r"\s*(?:&|/|\band\b|\bdan\b)\s*", n):
        if part in _ALIAS_INDEX:
            return _ALIAS_INDEX[part]
    return "custom"


# ---------------------------------------------------------------------------
# Comments: directives vs speaker notes
# ---------------------------------------------------------------------------
def classify_comment(body: str) -> Tuple[str, str, str]:
    """Return ('directive', key, value) or ('note', '', text) or ('empty', '', '')."""
    d = DIRECTIVE_RE.match(body)
    if d:
        return "directive", d.group(1).lower(), d.group(2)
    t = NOTES_PREFIX_RE.sub("", body.strip())
    t = re.sub(r"\s*\n\s*", " ", t).strip()
    return ("note", "", t) if t else ("empty", "", "")


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------
def split_frontmatter(raw: str) -> Tuple[Dict[str, str], str, int]:
    """Return (meta, body, body_start_line). Only top-level 'key: value' pairs are read."""
    text = raw.lstrip("\ufeff")
    lines = text.split("\n")
    i = 0
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i >= len(lines) or lines[i].strip() != "---":
        return {}, text, 1
    end = None
    for j in range(i + 1, len(lines)):
        if lines[j].strip() == "---":
            end = j
            break
    if end is None:
        return {}, text, 1
    meta: Dict[str, str] = {}
    k = i + 1
    while k < end:
        m = re.match(r"^([A-Za-z_][\w-]*)\s*:\s*(.*)$", lines[k])
        if m:
            key, val = m.group(1), m.group(2).strip()
            if val in ("|", ">", "|-", ">-"):
                block = []
                k += 1
                while k < end and (lines[k].startswith((" ", "\t")) or not lines[k].strip()):
                    block.append(lines[k])
                    k += 1
                meta[key] = "\n".join(block)
                continue
            meta[key] = val.strip("\"'")
        k += 1
    return meta, "\n".join(lines[end + 1:]), end + 2


def split_slides(body: str, first_line: int) -> List[Tuple[int, str]]:
    """Split on lines that contain only '---', ignoring those inside code fences."""
    out: List[Tuple[int, str]] = []
    buf: List[str] = []
    start = first_line
    in_fence = False
    for off, ln in enumerate(body.split("\n")):
        lineno = first_line + off
        if ln.strip().startswith("```"):
            in_fence = not in_fence
        if not in_fence and re.fullmatch(r"---\s*", ln):
            if "".join(buf).strip():
                out.append((start, "\n".join(buf)))
            buf, start = [], lineno + 1
            continue
        buf.append(ln)
    if "".join(buf).strip():
        out.append((start, "\n".join(buf)))
    return out


def _make_line(kind: str, lineno: int, raw: str, content: str) -> Line:
    content = normalize_backtick_tags(content)
    label, rest = split_label(content)
    clean, tags = extract_tags(rest)
    return Line(kind=kind, lineno=lineno, raw=raw, content=content, label=plain(label), text=plain(clean), tags=tags)


def parse_slide(index: int, start_line: int, raw: str) -> Slide:
    notes_parts: List[str] = []
    classes: List[str] = []

    def repl(m: "re.Match[str]") -> str:
        kind, key, val = classify_comment(m.group(1))
        if kind == "directive" and key == "class":
            classes.extend(c for c in re.findall(r"[A-Za-z0-9_-]+", val))
        elif kind == "note":
            notes_parts.append(val)
        return "\n" * m.group(0).count("\n")

    text = COMMENT_RE.sub(repl, raw)

    lines: List[Line] = []
    tables: List[Table] = []
    flow: List[List[str]] = []
    in_fence, fence_lang, fence_buf, fence_start = False, "", [], 0
    cur_table: Optional[Table] = None

    for off, ln in enumerate(text.split("\n")):
        lineno = start_line + off
        s = ln.strip()
        if s.startswith("```"):
            if not in_fence:
                in_fence, fence_lang, fence_buf, fence_start = True, s[3:].strip().lower(), [], lineno
            else:
                in_fence = False
                body = "\n".join(fence_buf)
                if fence_lang in ("flow", "mermaid"):
                    rows = parse_flow(body)
                    flow.extend(rows)
                    lines.append(Line(kind="flow", lineno=fence_start, raw=body, rows=rows))
                else:
                    lines.append(Line(kind="code", lineno=fence_start, raw=body, content=body))
            cur_table = None
            continue
        if in_fence:
            fence_buf.append(ln)
            continue
        if not s:
            cur_table = None
            continue
        m = re.match(r"^(#{1,3})\s+(.+?)\s*#*$", s)
        if m:
            cur_table = None
            lines.append(_make_line(f"h{len(m.group(1))}", lineno, ln, m.group(2)))
            continue
        if s.startswith("|") and s.endswith("|") and len(s) > 1:
            cells_raw = [c.strip() for c in s.strip("|").split("|")]
            if cells_raw and all(TABLE_SEP_CELL_RE.fullmatch(c) for c in cells_raw if c):
                continue
            content = normalize_backtick_tags(s)
            _, tags = extract_tags(content)
            cells = [plain(extract_tags(normalize_backtick_tags(c))[0]) for c in cells_raw]
            kind = "table_head" if cur_table is None else "table_row"
            text = " ".join(cells) if kind == "table_head" else " ".join(cells[1:])
            line = Line(kind=kind, lineno=lineno, raw=ln, content=content, label=cells[0] if cells else "",
                        text=text, tags=tags, cells=cells)
            if cur_table is None:
                cur_table = Table(head=line)
                tables.append(cur_table)
            else:
                cur_table.rows.append(line)
            lines.append(line)
            continue
        cur_table = None
        img = IMAGE_RE.match(s)
        if img:
            lines.append(Line(kind="image", lineno=lineno, raw=ln, content=s, text=img.group("alt"),
                              src=img.group("src")))
            continue
        q = re.match(r"^>\s?(.*)$", s)
        if q:
            lines.append(_make_line("quote", lineno, ln, q.group(1)))
            continue
        b = re.match(r"^[*\-+]\s+(.*)$", s)
        if b:
            lines.append(_make_line("bullet", lineno, ln, b.group(1)))
            continue
        o = re.match(r"^\d+[.)]\s+(.*)$", s)
        if o:
            lines.append(_make_line("ol", lineno, ln, o.group(1)))
            continue
        lines.append(_make_line("para", lineno, ln, s))

    if in_fence and fence_buf:
        lines.append(Line(kind="code", lineno=fence_start, raw="\n".join(fence_buf), content="\n".join(fence_buf)))

    h1 = next((l.text for l in lines if l.kind == "h1"), "")
    h2 = next((l.text for l in lines if l.kind == "h2"), "")
    h3 = next((l.text for l in lines if l.kind == "h3"), "")
    heading, level = (h2, 2) if h2 else ((h1, 1) if h1 else ((h3, 3) if h3 else ("", 0)))

    label, title, legacy = "", heading, False
    m = HEADING_LABEL_RE.match(heading) if heading else None
    if m:
        label, title, legacy = m.group("label").strip(), m.group("title").strip(), bool(m.group("prefix"))
    role = role_for_label(label) if label else "custom"
    if role == "custom" and not label and index == 1:
        role = "purpose"

    return Slide(index=index, start_line=start_line, raw=raw, classes=classes,
                 notes="\n\n".join(notes_parts).strip(), lines=lines, tables=tables, flow=flow,
                 heading=heading, heading_level=level, h1=h1, h2=h2, label=label, title=title, role=role,
                 legacy_prefix=legacy)


def parse_deck(source, lang: Optional[str] = None) -> Deck:
    """Parse a deck from a Path or a Markdown string. lang: 'en' | 'id' | None (front matter, then auto)."""
    path: Optional[Path] = None
    if isinstance(source, Path):
        path = source
        raw = source.read_text(encoding="utf-8", errors="replace")
    else:
        raw = str(source)
    raw = raw.replace("\r\n", "\n")
    meta, body, body_start = split_frontmatter(raw)
    slides = [parse_slide(i, ln, txt) for i, (ln, txt) in enumerate(split_slides(body, body_start), start=1)]
    if lang in langdata.SUPPORTED_LANGS:
        use, src = lang, "cli"
    elif meta.get("lang") in langdata.SUPPORTED_LANGS:
        use, src = meta["lang"], "frontmatter"
    else:
        use, src = detect_language("\n".join(s.visible_text() + "\n" + s.notes for s in slides)), "auto"
    return Deck(path=path, raw=raw, meta=meta, slides=slides, lang=use, lang_source=src, body_start_line=body_start)


# ---------------------------------------------------------------------------
# Profiles
# ---------------------------------------------------------------------------
def _deep_merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_profile(name_or_path: str = "standard") -> dict:
    """Load a built-in profile by name, or a custom JSON file that may 'extends' a built-in one."""
    builtin = json.loads((ASSETS_DIR / "profiles.json").read_text(encoding="utf-8"))
    builtin = {k: v for k, v in builtin.items() if not k.startswith("_")}

    def resolve(p: dict, depth: int = 0) -> dict:
        if depth > 5:
            raise ValueError("profile 'extends' chain is too deep")
        parent = p.get("extends")
        if not parent:
            return dict(p)
        if parent not in builtin:
            raise ValueError(f"profile extends unknown profile '{parent}'")
        return _deep_merge(resolve(builtin[parent], depth + 1), {k: v for k, v in p.items() if k != "extends"})

    if name_or_path in builtin:
        prof = resolve(builtin[name_or_path])
        prof["name"] = name_or_path
        return prof
    p = Path(name_or_path)
    if p.is_file():
        custom = json.loads(p.read_text(encoding="utf-8"))
        custom.setdefault("extends", "standard")
        prof = resolve(custom)
        prof["name"] = p.stem
        return prof
    raise ValueError(f"unknown profile '{name_or_path}' (built-ins: {', '.join(sorted(builtin))}; or pass a .json file)")
