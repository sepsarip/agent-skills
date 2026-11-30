#!/usr/bin/env python3
"""
validate_deck.py — deterministic quality gate for a pitch deck written in Marp Markdown.

What it checks (see references/vc-benchmarks.md for the reasoning behind each rule):
  structure   slide count and required roles per profile, recommended order, action titles,
              headline length, speaker notes length, no leftover {{placeholders}} / TBD markers
  density     words per slide / bullet / label / table cell / headline (labels and tags do not count)
  provenance  every claim that contains a number carries [VERIFIED: src] [SOURCED: name year]
              [BOTTOMS-UP] or [ASSUMPTION]; sources are present; traction numbers are VERIFIED only;
              numbers in a headline are backed by the slide body
  arithmetic  TAM/SAM/SOM = customers x ACV and ordered; financial table is not a hockey stick and
              stays consistent with SOM; use-of-funds sums to ~100%; the ask has a milestone
  red flags   "no competitors", top-down "1% of the market", "proprietary AI" moats, SWOT,
              opening disclaimers, buzzwords, buried strong traction (English + Indonesian)

Modes:
  --mode draft   (default) [ASSUMPTION] items are allowed and listed for the founder to confirm
  --mode share   deck is about to leave the building: any [ASSUMPTION] is an error

Exit codes: 0 = pass, 1 = validation failed, 2 = usage error.
Python 3.8+ standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import deckkit as dk  # noqa: E402
import langdata as ld  # noqa: E402

MULT_RE = re.compile(r"×|✕|\*|\s[xX]\s")
FORMULA_MARK_RE = re.compile(r"[×✕*=÷/]|\s[xX]\s")
PERIOD_RE = re.compile(r"\b(?:year|yr|y|tahun|thn|fy|q|quarter|kuartal)\s*\d+\b", re.I)
TODO_RE = re.compile(r"\b(?:TODO|TBD|FIXME|XXX)\b|(?i:lorem ipsum)|[⟦⟧]")
GENERIC_TITLE_RE = re.compile(
    r"^(?:our|the|a|an)?\s*(?:problem|solution|market(?: size)?|product|traction|business model|competition|"
    r"team|financials?|ask|masalah|solusi|pasar|produk|traksi|tim|keuangan|kompetisi)s?\s*$", re.I)

# Phrases that may legitimately appear in a denial: "we do not claim to have no competition".
NEGATABLE = {"BANNED_NO_COMPETITORS", "BANNED_PROPRIETARY_AI", "BANNED_TOP_DOWN"}
NEGATION_RE = re.compile(r"\b(?:not|never|n't|no\s+longer|tidak|bukan|jangan)\b[^.!?\n]*$", re.I)


def first_unnegated(pat: "re.Pattern[str]", text: str):
    for m in pat.finditer(text):
        window = text[max(0, m.start() - 45): m.start()]
        if not NEGATION_RE.search(window):
            return m
    return None


MESSAGES = {
    "BANNED_NO_COMPETITORS": "Red flag: never claim 'no competitors'. Compare against the status quo and incumbents.",
    "BANNED_TOP_DOWN": "Red flag: top-down market claim. Use bottoms-up math (customers × ACV).",
    "BANNED_PROPRIETARY_AI": "Red flag: 'proprietary AI' is not a moat. Name a data flywheel, workflow integration, "
                             "distribution or switching cost.",
    "BANNED_SWOT": "Red flag: no SWOT matrices in a pitch deck.",
    "BANNED_DISCLAIMER": "Red flag: disclaimers do not belong in the deck (put legal text in the data room).",
}


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------
class Report:
    def __init__(self) -> None:
        self.items: List[Dict] = []

    def add(self, level: str, code: str, message: str, slide: Optional[int] = None) -> None:
        self.items.append({"level": level, "code": code, "slide": slide, "message": message})

    def error(self, code: str, message: str, slide: Optional[int] = None) -> None:
        self.add("error", code, message, slide)

    def warn(self, code: str, message: str, slide: Optional[int] = None) -> None:
        self.add("warning", code, message, slide)

    @property
    def errors(self) -> List[Dict]:
        return [i for i in self.items if i["level"] == "error"]

    @property
    def warnings(self) -> List[Dict]:
        return [i for i in self.items if i["level"] == "warning"]


def snippet(s: str, n: int = 70) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def compile_banned(lang: str) -> Dict[str, List["re.Pattern[str]"]]:
    out: Dict[str, List["re.Pattern[str]"]] = {}
    for code, per in ld.BANNED.items():
        pats = list(per.get("en", []))
        if lang != "en":
            pats += per.get(lang, [])
        out[code] = [re.compile(p, re.I) for p in pats]
    return out


# ---------------------------------------------------------------------------
# Traction strength (used for the "buried traction" red flag)
# ---------------------------------------------------------------------------
def traction_strength(slide: dk.Slide, lang: str, fin: dict) -> Optional[str]:
    fx = float(fin["fx_idr_per_usd"])
    texts = [l.full for l in slide.lines if l.kind in ("bullet", "ol", "quote", "para", "table_row")]
    best_arr = 0.0
    for t in texts:
        amounts = [a for a in dk.find_amounts(t, lang) if dk.is_money(a, t)]
        for m in re.finditer(r"\b(ARR|MRR)\b", t, re.I):
            near = sorted(amounts, key=lambda a: abs(a.start - m.start()))
            if near and abs(near[0].start - m.start()) <= 40:
                usd = dk.to_usd(near[0], lang, fx) * (12 if m.group(1).upper() == "MRR" else 1)
                best_arr = max(best_arr, usd)
    best_mom = 0.0
    for t in texts:
        for pat in ld.TRACTION_MOM:
            for m in re.finditer(pat, t, re.I):
                v = dk.norm_number(m.group(1), lang)
                if v is not None:
                    best_mom = max(best_mom, v)
    reasons = []
    if best_arr >= float(fin["strong_arr_usd"]):
        reasons.append(f"ARR ≈ ${dk.fmt_money(best_arr)}")
    if best_mom >= float(fin["strong_mom_pct"]):
        reasons.append(f"{best_mom:g}% month-over-month growth")
    return " and ".join(reasons) if reasons else None


# ---------------------------------------------------------------------------
# Core validation
# ---------------------------------------------------------------------------
def validate(deck: dk.Deck, profile: dict, mode: str = "draft", allow_placeholders: bool = False,
             ignore: Optional[List[str]] = None) -> Dict:
    rep = Report()
    lang = deck.lang
    lim = profile["limits"]
    chk = profile["checks"]
    fin = profile["finance"]
    banned = compile_banned(lang)
    buzz = [re.compile(p, re.I) for p in ld.BUZZWORDS["en"] + (ld.BUZZWORDS.get(lang, []) if lang != "en" else [])]
    slides = deck.slides
    ctx: Dict = {}
    assumptions: List[Dict] = []
    sources: List[Dict] = []
    tag_counts = {t: 0 for t in dk.TAGS}
    legacy_tags = 0

    # -- deck level ----------------------------------------------------------
    if not allow_placeholders:
        ph = sorted(set(dk.PLACEHOLDER_RE.findall(deck.raw)))
        if ph:
            rep.error("PLACEHOLDER", f"Unreplaced template placeholders: {', '.join(ph[:8])}"
                      + (" …" if len(ph) > 8 else ""))

    n = len(slides)
    if not (int(profile["min_slides"]) <= n <= int(profile["max_slides"])):
        rep.error("SLIDE_COUNT", f"{n} slides; profile '{profile['name']}' needs {profile['min_slides']}–"
                  f"{profile['max_slides']}.")

    present = {s.role for s in slides}
    for role in profile["required_roles"]:
        if role not in present:
            rep.error("ROLE_MISSING", f"No '{role}' slide found. Headings must look like '## {role.title()}: <action title>'"
                      " (or an Indonesian alias, see langdata.py).")
    seen = set()
    for s in slides:
        if s.role not in ("custom",) and s.role in seen:
            rep.warn("ROLE_DUPLICATE", f"A second '{s.role}' slide; merge them or rename the label.", s.index)
        seen.add(s.role)

    if chk.get("slide_order", True):
        order = profile["recommended_order"]
        early = int(fin["traction_early_slide"])
        seq = [(order.index(s.role), s) for s in slides if s.role in order
               and not (s.role == "traction" and s.index <= early)]
        for (a, _), (b, sb) in zip(seq, seq[1:]):
            if b < a:
                rep.warn("ORDER", f"'{sb.role}' appears after a slide that normally comes later "
                         f"(recommended: {' → '.join(order)}).", sb.index)
                break

    if any(s.legacy_prefix for s in slides):
        rep.warn("LEGACY_NUMBERING", "Headings use 'Slide N —'. Drop it: the renderer numbers slides, and numbers "
                 "break when slides are reordered.")

    # -- per slide -----------------------------------------------------------
    for s in slides:
        body = s.body_lines()
        table_rows = [l for l in s.lines if l.kind == "table_row"]
        claim_lines = body + table_rows
        slide_text = s.visible_text() + "\n" + s.notes

        # TODO markers
        m = TODO_RE.search(slide_text)
        if m:
            rep.error("TODO_MARKER", f"Unfinished marker '{m.group(0)}' left in the slide.", s.index)

        # heading / action title
        if not s.heading:
            rep.error("HEADING_MISSING", "Slide has no heading.", s.index)
        elif s.role == "purpose":
            if not s.h2:
                rep.error("PURPOSE_STATEMENT", "Slide 1 needs '# Company' plus '## Purpose: We help <who> <outcome> "
                          "by <how>'.", s.index)
            elif dk.count_words(s.title) < 6:
                rep.error("HEADING_GENERIC", f"Purpose statement is too short to say anything: “{snippet(s.title)}”.",
                          s.index)
        elif not s.label:
            rep.error("HEADING_PASSIVE", f"Heading “{snippet(s.heading)}” has no 'Label: Action title' form. "
                      "Investors skim headlines first: state the conclusion, e.g. "
                      "'## Problem: Mid-market shippers lose 3% of freight spend to bad invoices'.", s.index)
        else:
            tw = dk.count_words(s.title)
            norm_title = dk._norm_label(s.title)
            if tw < 4 or GENERIC_TITLE_RE.match(norm_title) or norm_title == dk._norm_label(s.label):
                rep.error("HEADING_GENERIC", f"Action title “{snippet(s.title)}” says nothing. State the conclusion.",
                          s.index)
        if s.heading and dk.count_words(s.title) > int(lim["words_per_headline"]):
            rep.error("HEADING_LONG", f"Headline has {dk.count_words(s.title)} words "
                      f"(max {lim['words_per_headline']}).", s.index)

        # headline numbers must be backed by the body
        if chk.get("headline_numbers", True) and s.role != "purpose" and s.heading:
            # "Year 3", "Tahun 2", "Q4" are period labels, not claims that need backing
            head_nums = dk.number_tokens(PERIOD_RE.sub(" ", s.title))
            if head_nums:
                body_nums = set()
                for l in claim_lines:
                    body_nums.update(dk.number_tokens(l.text))
                    for c in l.cells[1:]:
                        body_nums.update(dk.number_tokens(c))
                missing = [t for t in head_nums if t not in body_nums]
                if missing:
                    rep.error("HEADLINE_NUMBER_UNBACKED", f"Headline number(s) {', '.join(missing)} do not appear in a "
                              "tagged line of the slide body.", s.index)

        # speaker notes
        nw = dk.count_words(s.notes)
        if nw == 0:
            rep.error("NOTES_MISSING", "No speaker notes. Add a plain HTML comment with the 20–30 second script.", s.index)
        elif nw < int(lim["notes_min_words"]):
            rep.error("NOTES_SHORT", f"Speaker notes have {nw} words (min {lim['notes_min_words']}, about 20 seconds).",
                      s.index)
        elif nw > int(lim["notes_max_words"]):
            rep.warn("NOTES_LONG", f"Speaker notes have {nw} words (max {lim['notes_max_words']}, about 45 seconds).",
                     s.index)

        # density
        visual = 0
        for l in body:
            w = dk.count_words(l.text)
            visual += w
            if w > int(lim["words_per_bullet"]):
                rep.error("WORDS_BULLET", f"Line {l.lineno} has {w} words (max {lim['words_per_bullet']}): "
                          f"“{snippet(l.text, 50)}”.", s.index)
            if l.label and dk.count_words(l.label) > int(lim["words_per_label"]):
                rep.error("LABEL_LONG", f"Label “{snippet(l.label, 40)}” has more than {lim['words_per_label']} words; "
                          "labels are not a loophole for text.", s.index)
        if visual > int(lim["words_per_slide"]):
            rep.error("WORDS_SLIDE", f"Visual text has {visual} words (max {lim['words_per_slide']}). Move the rest "
                      "into speaker notes.", s.index)
        for t in s.tables:
            total = 0
            for l in [t.head] + t.rows:
                for c in l.cells:
                    w = dk.count_words(c)
                    total += w
                    if w > int(lim["words_per_cell"]):
                        rep.error("WORDS_CELL", f"Table cell “{snippet(c, 40)}” has {w} words "
                                  f"(max {lim['words_per_cell']}).", s.index)
            if total > int(lim["words_per_table"]):
                rep.error("WORDS_TABLE", f"Table has {total} words (max {lim['words_per_table']}).", s.index)
        for lane in s.flow:
            if len(lane) > int(lim["flow_max_steps"]):
                rep.warn("FLOW_LONG", f"Flow has {len(lane)} steps; keep it to {lim['flow_max_steps']} or fewer.", s.index)
            if any(dk.count_words(step) > 5 for step in lane):
                rep.warn("FLOW_LABEL_LONG", "A flow step has more than 5 words.", s.index)
        for l in s.lines:
            if l.kind == "image" and deck.path is not None:
                if re.match(r"(?i)^https?://", l.src):
                    rep.warn("IMAGE_REMOTE", f"Remote image {snippet(l.src, 50)} is blocked by the HTML deck's security "
                             "policy; download it and use a local path.", s.index)
                elif not l.src.startswith("data:") and not (deck.path.parent / l.src).is_file():
                    rep.warn("IMAGE_MISSING", f"Image not found: {l.src}", s.index)

        # buzzwords
        if chk.get("buzzwords", True):
            for pat in buzz:
                bm = pat.search(slide_text)
                if bm:
                    rep.warn("BUZZWORD", f"Vague hype word “{bm.group(0)}”. Say what it does, with a number.", s.index)
                    break

        # red-flag phrases
        for code, pats in banned.items():
            for pat in pats:
                bm = first_unnegated(pat, slide_text) if code in NEGATABLE else pat.search(slide_text)
                if not bm:
                    continue
                text = f"{MESSAGES[code]} Found: “{snippet(bm.group(0), 60)}”."
                if code == "BANNED_DISCLAIMER" and s.index > 2:
                    rep.warn(code, text, s.index)
                else:
                    rep.error(code, text, s.index)
                break

        # provenance tags
        if chk.get("provenance", True):
            for l in s.lines:
                for t in l.tags:
                    if t.status == "unknown":
                        rep.error("TAG_UNKNOWN", f"Unknown tag {t.raw}; did you mean [{t.suggestion}]?", s.index)
                        continue
                    if t.status == "legacy":
                        legacy_tags += 1
                    tag_counts[t.name] += 1
                    if t.name == "VERIFIED":
                        if not t.detail:
                            rep.error("TAG_NO_SOURCE", f"{t.raw} needs a source, e.g. [VERIFIED: founder brief] or "
                                      f"[VERIFIED: README.md]. Line {l.lineno}.", s.index)
                        else:
                            sources.append({"slide": s.index, "source": t.detail})
                    elif t.name == "SOURCED":
                        if not re.search(r"(?:19|20)\d{2}|https?://", t.detail):
                            rep.error("TAG_SOURCED_NO_REF", f"{t.raw} needs a name plus year or a URL, e.g. "
                                      f"[SOURCED: BPS 2025]. Line {l.lineno}.", s.index)
                        else:
                            sources.append({"slide": s.index, "source": t.detail})
                    elif t.name == "BOTTOMS-UP":
                        # table rows may take their formula from anywhere on the slide (a formula column or a line)
                        probe = s.visible_text() if l.cells else l.text
                        if dk.number_tokens(l.text) and not FORMULA_MARK_RE.search(probe):
                            rep.warn("BOTTOMSUP_NO_FORMULA", f"[BOTTOMS-UP] line {l.lineno} shows no formula. Show the "
                                     "multiplication, e.g. '40 hrs × $35 = $1,400'.", s.index)
                    elif t.name == "ASSUMPTION":
                        assumptions.append({"slide": s.index, "line": l.lineno, "text": snippet(l.full or l.text, 90),
                                            "note": t.detail})
                        if mode == "share":
                            rep.error("ASSUMPTION_REMAINS", f"[ASSUMPTION] still present (line {l.lineno}). Confirm it "
                                      "with the founder, retag it, or delete the claim before sharing.", s.index)
            for l in claim_lines:
                if l.kind == "table_row":
                    probe = " ".join(l.cells[1:])
                else:
                    if s.role == "purpose" and l.label and re.fullmatch(ld.EXEMPT_LABELS, l.label.strip().lower()):
                        continue
                    probe = l.text
                if dk.number_tokens(probe) and not l.tags:
                    rep.error("TAG_MISSING", f"Line {l.lineno} contains a number but no provenance tag: "
                              f"“{snippet(l.full, 60)}”.", s.index)

        # traction slide
        if s.role == "traction":
            for l in claim_lines:
                probe = " ".join(l.cells[1:]) if l.kind == "table_row" else l.text
                if dk.number_tokens(probe) and l.tags and not any(t.name == "VERIFIED" for t in l.tags):
                    rep.error("TRACTION_UNVERIFIED", f"Line {l.lineno}: traction numbers must be [VERIFIED: source]. "
                              "No source means no number: describe the status in words instead.", s.index)
            if chk.get("buried_traction", True):
                reason = traction_strength(s, lang, fin)
                if reason and s.index > int(fin["traction_early_slide"]):
                    rep.error("TRACTION_BURIED", f"Strong traction ({reason}) sits on slide {s.index}. Move it to "
                              "slide 2 and show it first.", s.index)

        # market slide
        if s.role == "market" and chk.get("market_math", True):
            check_market(s, lang, fin, rep, ctx)

        # financials slide
        if s.role == "financials" and chk.get("financial_math", True):
            check_financials(s, lang, fin, rep, ctx)

        # ask slide
        if s.role == "ask" and chk.get("ask_structure", True):
            check_ask(s, lang, rep)

        # competition slide
        if s.role == "competition" and chk.get("moat", True):
            if not re.search(ld.STATUS_QUO_KEYWORDS, slide_text, re.I):
                rep.warn("COMPETITION_STATUS_QUO", "No status-quo column. Your first competitor is the spreadsheet, "
                         "the agency or the manual process.", s.index)
            moat_rows = [r for t in s.tables for r in t.rows
                         if r.cells and re.search(r"moat|defens|pertahanan|keunggulan", r.cells[0], re.I)]
            if moat_rows:
                scope = " ".join(" ".join(r.cells) for r in moat_rows)
            else:   # no explicit moat row: look at the body, but never the headline (it may say "integration")
                scope = " ".join(l.full if l.kind in ("bullet", "ol", "quote", "para") else " ".join(l.cells)
                                 for l in s.lines if l.kind in ("bullet", "ol", "quote", "para", "table_row"))
            if not re.search(ld.MOAT_KEYWORDS, scope, re.I):
                rep.warn("MOAT_GENERIC", "No concrete moat named (data flywheel, workflow integration, distribution, "
                         "switching cost, regulation).", s.index)

        # product slide
        if s.role == "product" and not s.flow and not any(l.kind == "image" for l in s.lines):
            rep.warn("PRODUCT_NO_FLOW", "Show the product as a 3-step ```flow block (Input -> Engine -> Output) or a "
                     "screenshot.", s.index)

    if legacy_tags:
        rep.warn("LEGACY_TAG", f"{legacy_tags} legacy [FOUNDER-INPUT] tag(s). Use [VERIFIED: source] for facts the "
                 "founder gave you and [ASSUMPTION] for estimates that need confirming.")

    # -- apply --ignore ------------------------------------------------------
    if ignore:
        rep.items = [i for i in rep.items if i["code"] not in set(ignore)]

    note_words = sum(dk.count_words(s.notes) for s in slides)
    return {
        "file": str(deck.path) if deck.path else None,
        "profile": profile["name"],
        "lang": lang,
        "lang_source": deck.lang_source,
        "mode": mode,
        "errors": rep.errors,
        "warnings": rep.warnings,
        "outline": [{"slide": s.index, "role": s.role, "label": s.label, "title": s.title or s.heading} for s in slides],
        "assumptions": assumptions,
        "sources": unique_sources(sources),
        "stats": {
            "slides": n,
            "visual_words": [sum(dk.count_words(l.text) for l in s.body_lines()) for s in slides],
            "notes_words": note_words,
            "estimated_minutes": round(note_words / 150.0, 1),
            "tags": tag_counts,
        },
    }


def unique_sources(sources: List[Dict]) -> List[Dict]:
    seen, out = set(), []
    for x in sources:
        key = (x["slide"], x["source"])
        if key not in seen:
            seen.add(key)
            out.append(x)
    return out


# ---------------------------------------------------------------------------
# Slide-specific checks
# ---------------------------------------------------------------------------
def check_market(s: dk.Slide, lang: str, fin: dict, rep: Report, ctx: Dict) -> None:
    tol = float(fin["math_tolerance"])
    seg_values: Dict[str, float] = {}
    found = False
    for t in s.tables:
        for r in t.rows:
            seg = re.match(r"(?i)^\W*(tam|sam|som)\b", r.cells[0] if r.cells else "")
            if not seg:
                continue
            found = True
            name = seg.group(1).upper()
            cells = r.cells[1:]
            formula_cell = next((c for c in cells if MULT_RE.search(c)), None)
            value_cell = None
            for c in reversed(cells):
                if c is formula_cell:
                    continue
                a = dk.first_amount(c, lang)
                if a and dk.is_money(a, c):
                    value_cell = c
                    break
            value = dk.first_amount(value_cell, lang) if value_cell else None
            if value is not None:
                seg_values[name] = value.value
                if name == "SOM":
                    ctx["som"] = value
            if formula_cell is None:
                rep.error("MARKET_NO_FORMULA", f"{name} has no bottoms-up formula. Write 'customers × ACV' in the "
                          "formula column.", s.index)
                continue
            prod = dk.eval_formula(formula_cell, lang)
            if prod is None or value is None:
                rep.warn("MARKET_UNCHECKABLE", f"Could not read the {name} formula or value, so the arithmetic is "
                         f"unchecked: “{snippet(formula_cell, 40)}”.", s.index)
            elif abs(prod - value.value) / max(abs(value.value), 1.0) > tol:
                rep.error("MARKET_MATH", f"{name}: “{snippet(formula_cell, 40)}” = {dk.fmt_money(prod)} but the table "
                          f"says {dk.fmt_money(value.value)}.", s.index)
    if not found:
        rep.warn("MARKET_NO_TABLE", "No TAM / SAM / SOM rows found. Use a table with those row labels so the "
                 "arithmetic can be checked.", s.index)
        return
    if "TAM" in seg_values and "SAM" in seg_values and seg_values["SAM"] > seg_values["TAM"]:
        rep.error("MARKET_ORDER", "SAM is larger than TAM.", s.index)
    if "SAM" in seg_values and "SOM" in seg_values and seg_values["SOM"] > seg_values["SAM"]:
        rep.error("MARKET_ORDER", "SOM is larger than SAM.", s.index)


def _row_values(row: dk.Line, lang: str) -> List[dk.Amount]:
    out = []
    for c in row.cells[1:]:
        a = dk.first_amount(c, lang)
        if a is not None:
            out.append(a)
    return out


def check_financials(s: dk.Slide, lang: str, fin: dict, rep: Report, ctx: Dict) -> None:
    arr_row = cust_row = None
    for t in s.tables:
        for r in t.rows:
            label = r.cells[0] if r.cells else ""
            if arr_row is None and re.search(ld.FIN_ROW_ARR, label, re.I):
                arr_row = r
            elif cust_row is None and re.search(ld.FIN_ROW_CUSTOMERS, label, re.I):
                cust_row = r
    if arr_row is None:
        rep.warn("FIN_NO_TABLE", "No ARR / revenue row found in a financial table, so growth is unchecked.", s.index)
        return
    arr = _row_values(arr_row, lang)
    if len(arr) >= 3 and arr[0].value > 0:
        ratio = arr[-1].value / arr[0].value
        if ratio > float(fin["max_arr_multiple_y3_y1"]):
            rep.error("FIN_HOCKEY", f"ARR grows {ratio:.0f}× from year 1 to year 3 (max {fin['max_arr_multiple_y3_y1']}×). "
                      "Tie each year to customers × ACV.", s.index)
    for a, b in zip(arr, arr[1:]):
        if a.value > 0 and b.value / a.value > float(fin["max_yoy_step"]):
            rep.warn("FIN_YOY", f"ARR jumps {b.value / a.value:.1f}× in one year; investors will ask what drives it.", s.index)
            break
    if cust_row is not None:
        cust = _row_values(cust_row, lang)
        k = min(len(cust), len(arr))
        if k >= 2:
            acvs = [arr[i].value / cust[i].value for i in range(k) if cust[i].value > 0]
            if len(acvs) >= 2 and min(acvs) > 0 and max(acvs) / min(acvs) > float(fin["acv_drift"]):
                rep.warn("FIN_ACV_DRIFT", f"Implied ACV (ARR ÷ customers) swings from {dk.fmt_money(min(acvs))} to "
                         f"{dk.fmt_money(max(acvs))}. Explain it or fix the table.", s.index)
    som = ctx.get("som")
    if som is not None and arr:
        fx = float(fin["fx_idr_per_usd"])
        if dk.to_usd(arr[-1], lang, fx) > dk.to_usd(som, lang, fx) * 1.1:
            rep.warn("FIN_SOM_EXCEEDED", "Year-3 ARR is larger than the SOM on the market slide.", s.index)


def check_ask(s: dk.Slide, lang: str, rep: Report) -> None:
    lines = s.body_lines() + [l for l in s.lines if l.kind == "table_row"]
    # the raise itself: ignore lines about milestones, the use-of-funds split, or ARR targets
    raise_lines = [l for l in lines if not re.search(ld.MILESTONE_KEYWORDS + "|" + ld.FUNDS_KEYWORDS, l.label, re.I)
                   and not re.search(r"\b(?:ARR|MRR)\b", l.text)]
    has_money = any(dk.is_money(a, l.text) for l in raise_lines for a in dk.find_amounts(l.text, lang))
    if not has_money:
        rep.error("ASK_AMOUNT", "No amount of money found. State how much you are raising.", s.index)

    funds_pct = None
    for l in lines:
        pcts = [dk.norm_number(p, lang) for p in re.findall(r"(\d+(?:[.,]\d+)?)\s*%", l.full)]
        pcts = [p for p in pcts if p is not None]
        if len(pcts) >= 2 and (funds_pct is None or re.search(ld.FUNDS_KEYWORDS, l.full, re.I)):
            funds_pct = pcts
    if funds_pct is None:
        rep.error("ASK_FUNDS_MISSING", "No use-of-funds split (e.g. 'Engineering 45%, Sales 40%, Ops 15%').", s.index)
    elif not (98 <= sum(funds_pct) <= 102):
        rep.error("ASK_FUNDS_SUM", f"Use of funds adds up to {sum(funds_pct):g}%, not 100%.", s.index)

    ms_lines = [l for l in lines if re.search(ld.MILESTONE_KEYWORDS, l.full, re.I) and dk.number_tokens(l.text)]
    if not ms_lines:
        rep.error("ASK_MILESTONE", "No milestone with a number. Say what the money unlocks, e.g. 'Milestones: "
                  "$2M ARR from 65 customers in 18 months'.", s.index)
    elif not any(re.search(ld.HORIZON_KEYWORDS, l.full, re.I) for l in ms_lines):
        rep.warn("ASK_HORIZON", "Milestone has no time horizon (typically 18–24 months).", s.index)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def format_report(result: Dict, strict: bool, outline: bool, checklist: bool) -> str:
    errs, warns = result["errors"], result["warnings"]
    failed = bool(errs) or (strict and bool(warns))
    out: List[str] = []
    head = (f"[profile: {result['profile']} | lang: {result['lang']} ({result['lang_source']}) | mode: {result['mode']}]")
    if failed:
        out.append(f"❌ VALIDATION FAILED: {len(errs)} error(s), {len(warns)} warning(s) {head}")
    else:
        out.append(f"✅ VALIDATION PASSED: {len(warns)} warning(s) {head}")

    def row(level: str, i: Dict) -> str:
        where = f"slide {i['slide']}" if i["slide"] else "deck"
        return f"  {level:<7} {where:<9} {i['code']}: {i['message']}"

    for i in errs:
        out.append(row("ERROR", i))
    for i in warns:
        out.append(row("WARNING", i))
    st = result["stats"]
    out.append(f"  stats: {st['slides']} slides, speaker script ≈ {st['estimated_minutes']} min, "
               f"tags {', '.join(f'{k} {v}' for k, v in st['tags'].items())}")
    if outline:
        out.append("\nHeadline read-through (the 2-minute skim test; does this read as a story?):")
        for o in result["outline"]:
            label = f"{o['label']}: " if o["label"] else ""
            out.append(f"  {o['slide']:>2}. {label}{o['title']}")
    if checklist:
        out.append("\nFounder checklist: confirm or replace these before sharing:")
        if not result["assumptions"]:
            out.append("  (no [ASSUMPTION] items)")
        for a in result["assumptions"]:
            extra = f"  ← {a['note']}" if a["note"] else ""
            out.append(f"  - slide {a['slide']}: {a['text']}{extra}")
        if result["sources"]:
            out.append("Sources to be ready to defend:")
            for src in result["sources"]:
                out.append(f"  - slide {src['slide']}: {src['source']}")
    return "\n".join(out)


def main(argv: Optional[List[str]] = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="Validate a Marp pitch deck Markdown file.")
    ap.add_argument("deck_file", help="Path to deck.md")
    ap.add_argument("--profile", default="standard", help="standard | pre-revenue | teaser | demo-day | path/to/profile.json")
    ap.add_argument("--lang", choices=["auto", "en", "id"], default="auto", help="Deck language (default: front matter, then auto-detect)")
    ap.add_argument("--mode", choices=["draft", "share"], default="draft", help="share = fail on any [ASSUMPTION]")
    ap.add_argument("--strict", action="store_true", help="Treat warnings as failures")
    ap.add_argument("--max-words", type=int, help="Override visual words per slide")
    ap.add_argument("--min-slides", type=int)
    ap.add_argument("--max-slides", type=int)
    ap.add_argument("--allow-placeholders", action="store_true", help="Do not fail on {{PLACEHOLDER}} (for linting templates)")
    ap.add_argument("--ignore", default="", help="Comma-separated issue codes to suppress, e.g. ORDER,BUZZWORD")
    ap.add_argument("--outline", action="store_true", help="Print the headline read-through")
    ap.add_argument("--checklist", action="store_true", help="Print [ASSUMPTION] items and sources to confirm")
    ap.add_argument("--json", action="store_true", help="Print the full result as JSON")
    args = ap.parse_args(argv)

    path = Path(args.deck_file)
    if not path.is_file():
        print(f"[FAIL] File not found: {path}", file=sys.stderr)
        return 2
    try:
        profile = dk.load_profile(args.profile)
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 2
    if args.max_words:
        profile["limits"]["words_per_slide"] = args.max_words
    if args.min_slides:
        profile["min_slides"] = args.min_slides
    if args.max_slides:
        profile["max_slides"] = args.max_slides

    deck = dk.parse_deck(path, None if args.lang == "auto" else args.lang)
    result = validate(deck, profile, mode=args.mode, allow_placeholders=args.allow_placeholders,
                      ignore=[c.strip() for c in args.ignore.split(",") if c.strip()])
    failed = bool(result["errors"]) or (args.strict and bool(result["warnings"]))
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(format_report(result, args.strict, args.outline, args.checklist))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
