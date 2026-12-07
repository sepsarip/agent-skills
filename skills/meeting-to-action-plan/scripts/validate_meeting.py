#!/usr/bin/env python3
"""
validate_meeting.py - Deterministic validator for meeting-report.md.

Structure (always checked)
  - no unreplaced {{PLACEHOLDERS}}
  - every lifecycle tag ([ACTIVE]/[OVERTURNED]/[NEEDS-REVIEW]) on a table row or list item
    carries a @[HH:MM:SS] / @[HH:MM:SS - HH:MM:SS] / @[HH:MM:SS -> HH:MM:SS] citation
  - dispatch JSON: required keys, enums, ISO 8601 dates, confidence in [0,1], coreference
    clarity, only ACTIVE items, no Unassigned/TBD on ACTIVE items
  - Section 3 table <-> JSON agree; TRI-* items never reach the JSON; every OVERTURNED
    decision has an ACTIVE successor

Grounding (checked when --transcript-meta parsed_meeting.json is supplied)
  - citations fall inside the recording
  - every verbatim quote really occurs in the transcript (normalized), near its timestamp
  - assignees are in the roster or named in the transcript; when the speaker at the cited
    moment is unknown, the assignee must be named in the nearby text (never guess speakers)
  - due dates are not before the meeting, and match relative phrases in the quote
    ("besok", "next Tuesday", "Jumat ini", "end of week") per the anchor calendar

Errors fail the run (exit 1). Warnings print but pass unless --strict.
Python 3.8+, stdlib only.
"""

import argparse
import datetime
import difflib
import json
import re
import sys
import unicodedata
from pathlib import Path

PLACEHOLDER_RE = re.compile(r"\{\{[A-Z0-9_]+\}\}")
TS_RE = re.compile(r"@\[(\d{2}:\d{2}:\d{2})(?:\s*(?:->|-|\u2192)\s*(\d{2}:\d{2}:\d{2}))?\]")
BARE_TS_RE = re.compile(r"(\d{2}:\d{2}:\d{2})(?:\s*(?:->|-|\u2192)\s*(\d{2}:\d{2}:\d{2}))?")
STATE_RE = re.compile(r"\[(ACTIVE|OVERTURNED|NEEDS-REVIEW)\]")
ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}(?:T(\d{2}):(\d{2})(?::(\d{2}))?(?:Z|[+-]\d{2}:\d{2})?)?$")
VAGUE_RE = re.compile(
    r"\b(fix it|do that|do it|handle it|check that|take care of (?:it|that|this)|follow ?up on that|"
    r"benerin itu|kerjakan itu|selesaikan itu|urus itu|urus hal tersebut)\b", re.I)
PRONOUN_TAIL_RE = re.compile(r"\b(it|that|this|them|those|itu|ini|tersebut)\s*[.!]?$", re.I)
REQUIRED_JSON_KEYS = {
    "task_id", "task_name", "assignee", "due_date_iso", "status", "lifecycle_state", "priority",
    "definition_of_done", "context_timestamp", "verbatim_source_quote", "confidence_score",
}
STATUS_OK = {"todo", "in progress", "done", "blocked"}
PRIORITY_OK = {"critical", "high", "medium", "low", "p0", "p1", "p2", "p3"}
WEEKDAYS_EN = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
WEEKDAYS_ID = ["senin", "selasa", "rabu", "kamis", "jumat", "sabtu", "minggu"]


# --------------------------------------------------------------------------- #
def hms_to_seconds(hms: str) -> int:
    p = [int(x) for x in hms.split(":")]
    return p[0] * 3600 + p[1] * 60 + p[2]


def norm(s: str) -> str:
    """Case/punctuation/quote-insensitive form used to compare quotes with transcript text."""
    s = unicodedata.normalize("NFKC", str(s)).casefold()
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("'", "")
    s = re.sub(r"[^\w\s]", " ", s)
    return " ".join(s.split())


def valid_iso(val: str) -> bool:
    if val == "TBD":
        return True
    m = ISO_RE.match(val)
    if not m:
        return False
    try:
        datetime.date.fromisoformat(val[:10])
    except ValueError:
        return False
    h, mi, se = m.group(1), m.group(2), m.group(3)
    return (h is None) or (int(h) < 24 and int(mi) < 60 and (se is None or int(se) < 60))


def split_row(line: str) -> list:
    inner = line.strip()[1:-1]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", inner)]


def prose_lines(raw: str) -> list:
    """(lineno, text) for lines outside fenced code blocks."""
    out, fenced = [], False
    for i, ln in enumerate(raw.splitlines(), 1):
        if ln.strip().startswith("```"):
            fenced = not fenced
            continue
        if not fenced:
            out.append((i, ln))
    return out


def iter_tables(lines: list):
    i = 0
    while i < len(lines):
        ln = lines[i][1].strip()
        if ln.startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1][1]):
            header, rows = split_row(ln), []
            i += 2
            while i < len(lines) and lines[i][1].strip().startswith("|"):
                rows.append((lines[i][0], split_row(lines[i][1])))
                i += 1
            yield header, rows
        else:
            i += 1


def ts_window(text: str):
    """(start_sec, end_sec) spanning every timestamp in text, or None."""
    secs = []
    for m in BARE_TS_RE.finditer(text):
        secs.append(hms_to_seconds(m.group(1)))
        if m.group(2):
            secs.append(hms_to_seconds(m.group(2)))
    return (min(secs), max(secs)) if secs else None


# --------------------------------------------------------------------------- #
class Transcript:
    def __init__(self, meta: dict):
        self.meta = meta
        self.utts = [(u["start_sec"], u["end_sec"], u.get("speaker", ""), u["text"], norm(u["text"]))
                     for u in meta.get("utterances", [])]
        self.all_norm = " ".join(u[4] for u in self.utts)
        self.roster = [norm(n) for n in meta.get("speakers_detected", [])]
        self.anchor = None
        cal = meta.get("relative_calendar") or {}
        try:
            self.anchor = datetime.date.fromisoformat(cal.get("anchor_date_iso", ""))
        except ValueError:
            pass
        self.cal = cal
        self.max_seconds = meta.get("max_seconds")

    def window(self, start, end, slack=60):
        return [u for u in self.utts if u[1] >= start - slack and u[0] <= end + slack]

    def quote_status(self, quote: str, cite):
        """'ok' | 'far' (exists but not near citation) | 'missing' | 'skip'."""
        frags = [norm(f) for f in re.split(r"\.\.\.|\u2026|\[\.\.\.\]", quote)]
        frags = [f for f in frags if len(f) >= 6]
        if not frags:
            return "skip"
        if not all(f in self.all_norm for f in frags):
            return "missing"
        if cite:
            near = " ".join(u[4] for u in self.window(cite[0], cite[1]))
            if not all(f in near for f in frags):
                return "far"
        return "ok"

    def closest(self, quote: str):
        q, best = norm(quote), (0.0, "")
        for u in self.utts:
            sm = difflib.SequenceMatcher(None, q, u[4])
            if sm.real_quick_ratio() < 0.4:
                continue
            r = sm.ratio()
            if r > best[0]:
                best = (r, u[3])
        return best[1] if best[0] >= 0.5 else ""

    def name_known(self, name: str) -> bool:
        n = norm(name)
        if not n:
            return False
        for r in self.roster:
            if n == r or r.startswith(n + " ") or n.startswith(r + " "):
                return True
        return f" {n} " in f" {self.all_norm} "

    def locate(self, quote: str, cite):
        """Indices of the utterances that actually contain the quote (matched by text, so timestamp
        fuzziness can't pull in unrelated turns). Falls back to strict timestamp overlap."""
        center = (cite[0] + cite[1]) / 2 if cite else 0
        found = set()
        for frag in [norm(f) for f in re.split(r"\.\.\.|\u2026|\[\.\.\.\]", quote)]:
            if len(frag) < 6:
                continue
            cands = []
            for i, u in enumerate(self.utts):
                if frag in u[4]:
                    cands.append(((i,), abs((u[0] + u[1]) / 2 - center)))
                elif i + 1 < len(self.utts) and frag in (u[4] + " " + self.utts[i + 1][4]):
                    cands.append(((i, i + 1), abs((u[0] + self.utts[i + 1][1]) / 2 - center)))
            if cands:
                found.update(min(cands, key=lambda c: c[1])[0])
        if found or not cite:
            return sorted(found)
        if cite[1] > cite[0]:
            return [i for i, u in enumerate(self.utts) if u[1] > cite[0] and u[0] < cite[1]]
        return [i for i, u in enumerate(self.utts) if u[0] <= cite[0] <= u[1]]

    def neighborhood(self, quote: str, cite):
        """The quoted turns plus the ONE turn before them (direct address: 'Budi, can you...?' -> 'Yes, I will').
        Turn-based, not time-based, and deliberately not looking forward: if the name isn't there, route to
        review instead of guessing."""
        idx = self.locate(quote, cite)
        return self.utts[max(min(idx) - 1, 0):max(idx) + 1] if idx else []

    @staticmethod
    def names_in(name: str, utts) -> bool:
        n = norm(name)
        first = n.split(" ")[0] if n else ""
        text = " ".join(u[4] for u in utts)
        return bool(n) and (f" {n} " in f" {text} " or (bool(first) and f" {first} " in f" {text} "))

    @staticmethod
    def spoke_in(name: str, utts) -> bool:
        n = norm(name)
        return any(norm(u[2]) == n or norm(u[2]).startswith(n + " ") for u in utts)

    def expected_dates(self, quote: str) -> set:
        """Dates implied by relative phrases inside the quote, per the anchor calendar."""
        q, c, out = norm(quote), self.cal, set()
        if not c:
            return out
        if re.search(r"\b(besok|tomorrow)\b", q):
            out.add(c.get("tomorrow_besok"))
        if re.search(r"\b(hari ini|today)\b", q):
            out.add(c.get("today"))
        if re.search(r"\blusa\b", q):
            out.add(c.get("day_after_tomorrow_lusa"))
        if re.search(r"\b(end of (?:the )?week|eow|akhir minggu|akhir pekan ini)\b", q):
            eow = c.get("end_of_week_friday_1700")
            if eow and not c.get("end_of_week_ambiguous"):
                out.add(eow[:10])
        for en in WEEKDAYS_EN:
            if re.search(r"\bnext %s\b" % en, q) and c.get("next_weekday", {}).get(en):
                out.add(c["next_weekday"][en]["date_iso"])
            if re.search(r"\bthis %s\b" % en, q) and c.get("this_weekday", {}).get(en):
                out.add(c["this_weekday"][en]["date_iso"])
        for idn in WEEKDAYS_ID:
            if re.search(r"\b%s depan\b" % idn, q) and c.get("next_weekday", {}).get(idn):
                out.add(c["next_weekday"][idn]["date_iso"])
            if re.search(r"\b%s ini\b" % idn, q) and c.get("this_weekday", {}).get(idn):
                out.add(c["this_weekday"][idn]["date_iso"])
        return {d for d in out if d}


# --------------------------------------------------------------------------- #
def report_quote(quote, cite, tr, errors, warnings, where):
    status = tr.quote_status(quote, cite)
    if status == "missing":
        hint = tr.closest(quote)
        errors.append(f"{where}: quote not found in transcript (not verbatim / possible hallucination): "
                      f"\"{quote[:70]}\"" + (f" | closest utterance: \"{hint[:70]}\"" if hint else ""))
    elif status == "far":
        warnings.append(f"{where}: quote exists in the transcript but NOT near its cited timestamp: \"{quote[:60]}\"")


def check_item(item, tid, tr, errors, warnings, missing=frozenset()):
    has = lambda k: k not in missing  # noqa: E731  (absent keys are already reported once)
    tname = str(item.get("task_name", ""))
    if has("task_name") and (VAGUE_RE.search(tname) or PRONOUN_TAIL_RE.search(tname.strip()) or len(tname.split()) < 4):
        errors.append(f"Task '{tid}' failed Coreference Resolution ('{tname}'). Use verb + specific target "
                      "(+ outcome); no bare pronouns.")
    due = str(item.get("due_date_iso", ""))
    if has("due_date_iso") and not valid_iso(due):
        errors.append(f"Task '{tid}' has invalid ISO 8601 due_date_iso: '{due}'.")
    assignee, state = str(item.get("assignee", "")), str(item.get("lifecycle_state", ""))
    if has("lifecycle_state") and state != "ACTIVE":
        errors.append(f"Task '{tid}' has lifecycle_state '{state}' in the dispatch JSON. Only ACTIVE items may be "
                      "dispatched; keep OVERTURNED / NEEDS-REVIEW items out of the JSON.")
    if (has("assignee") and has("due_date_iso")) and (assignee.lower() in {"unassigned", "tbd", ""} or due == "TBD"):
        errors.append(f"Task '{tid}' has Unassigned owner or TBD due date but is in the ACTIVE dispatch JSON. "
                      "Route incomplete items to the NEEDS-REVIEW queue.")
    conf = item.get("confidence_score")
    if has("confidence_score") and (isinstance(conf, bool) or not isinstance(conf, (int, float)) or not 0 <= conf <= 1):
        errors.append(f"Task '{tid}' confidence_score must be a number between 0 and 1 (got {conf!r}).")
    if has("status") and str(item.get("status", "")).lower() not in STATUS_OK:
        warnings.append(f"Task '{tid}' status '{item.get('status')}' is not one of Todo/In Progress/Done/Blocked.")
    if has("priority") and str(item.get("priority", "")).lower() not in PRIORITY_OK:
        warnings.append(f"Task '{tid}' priority '{item.get('priority')}' is not Critical/High/Medium/Low (P0-P3).")
    if has("definition_of_done") and not str(item.get("definition_of_done", "")).strip():
        errors.append(f"Task '{tid}' has an empty definition_of_done.")
    ctx = str(item.get("context_timestamp", ""))
    cite = ts_window(ctx)
    if has("context_timestamp") and not cite:
        errors.append(f"Task '{tid}' context_timestamp '{ctx}' is not [HH:MM:SS] or [HH:MM:SS - HH:MM:SS].")
    quote = str(item.get("verbatim_source_quote", ""))
    if has("verbatim_source_quote") and len(norm(quote)) < 6:
        errors.append(f"Task '{tid}' has an empty/too-short verbatim_source_quote.")
    if not tr:
        return
    if cite and tr.max_seconds and cite[1] > tr.max_seconds + 30:
        errors.append(f"Task '{tid}' context_timestamp {ctx} exceeds recording duration ({tr.max_seconds}s).")
    if has("verbatim_source_quote"):
        report_quote(quote, cite, tr, errors, warnings, where=f"Task '{tid}'")

    # owner grounding
    if has("assignee") and assignee.lower() not in {"unassigned", "tbd", ""}:
        for part in re.split(r"\s*(?:,|&|/|\band\b|\bdan\b)\s*", assignee):
            if not part:
                continue
            if not tr.name_known(part):
                errors.append(f"Task '{tid}' assignee '{part}' is neither in speakers_detected nor named in the "
                              "transcript (invented owner?). Use Unassigned + NEEDS-REVIEW.")
                continue
            if cite:
                near = tr.neighborhood(quote, cite)
                if near and not tr.spoke_in(part, near) and not tr.names_in(part, near):
                    unknown_only = all(u[2] in ("", "Unknown_Speaker") for u in near)
                    msg = "Task '%s' assignee '%s' neither speaks nor is named in the cited turns %s" % (tid, part, ctx)
                    if unknown_only:
                        errors.append(msg + " (quoted turns + the turn before), and the speakers there are unlabeled: do not guess who "
                                      "said 'I'll do it'. Route to NEEDS-REVIEW.")
                    else:
                        warnings.append(msg + ". Check the attribution.")

    # dates
    if valid_iso(due) and due != "TBD" and tr.anchor:
        d = datetime.date.fromisoformat(due[:10])
        if d < tr.anchor:
            warnings.append(f"Task '{tid}' due {due[:10]} is BEFORE the meeting date {tr.anchor}.")
        elif (d - tr.anchor).days > 366:
            warnings.append(f"Task '{tid}' due {due[:10]} is more than a year after the meeting; year typo?")
        expected = tr.expected_dates(quote)
        if expected and due[:10] not in expected:
            warnings.append(f"Task '{tid}' due {due[:10]} does not match the relative date in its quote "
                            f"(calendar says {', '.join(sorted(expected))}).")


def validate_report(report_path: Path, meta_path: Path = None):
    errors, warnings = [], []
    raw = report_path.read_text(encoding="utf-8", errors="replace")
    lines = prose_lines(raw)

    tr = None
    if meta_path:
        if not meta_path.exists():
            errors.append(f"Transcript metadata file not found: {meta_path}")
        else:
            try:
                tr = Transcript(json.loads(meta_path.read_text(encoding="utf-8")))
            except Exception as exc:  # noqa: BLE001
                errors.append(f"Failed to read transcript metadata JSON: {exc}")
    else:
        warnings.append("No --transcript-meta supplied: quotes, owners, dates and timestamp bounds were NOT verified.")
    if tr and tr.meta.get("timestamps_synthetic"):
        warnings.append("Transcript timestamps are ESTIMATED (input had none); citations are approximate.")

    # 1. placeholders
    ph = sorted(set(PLACEHOLDER_RE.findall(raw)))
    if ph:
        errors.append(f"Unreplaced template placeholders detected: {', '.join(ph)}")

    # 2. citations: presence, order, bounds
    ts_all = TS_RE.findall(raw)
    if not ts_all:
        errors.append("No @[HH:MM:SS - HH:MM:SS] timestamp citations found in report.")
    for start, end in ts_all:
        s = hms_to_seconds(start)
        e = hms_to_seconds(end) if end else s
        if end and e < s:
            errors.append(f"Invalid timestamp range @[{start} - {end}]: end time precedes start time.")
        if tr and tr.max_seconds and e > tr.max_seconds + 30:
            errors.append(f"Out-of-bounds timestamp @[{start}{' - ' + end if end else ''}] exceeds recording "
                          f"duration ({tr.max_seconds}s).")

    # 2b. every lifecycle tag on a table row / list item needs its own citation
    tables = list(iter_tables(lines))
    table_line_nos = set()
    for header, rows in tables:
        for lineno, cells in rows:
            table_line_nos.add(lineno)
            joined = " | ".join(cells)
            if STATE_RE.search(joined) and not TS_RE.search(joined):
                errors.append(f"Line {lineno}: lifecycle tag without an @[HH:MM:SS] citation: {joined[:80]}")
    for lineno, ln in lines:
        s = ln.strip()
        if lineno in table_line_nos or not re.match(r"^([-*]|\d+\.)\s", s):
            continue
        if STATE_RE.search(s) and not TS_RE.search(s):
            errors.append(f"Line {lineno}: lifecycle tag without an @[HH:MM:SS] citation: {s[:80]}")

    # 3. dispatch JSON
    json_ids = []
    blocks = re.findall(r"```json\s*(.*?)\s*```", raw, flags=re.S)
    if not blocks:
        errors.append("Missing ```json ... ``` Constrained Action Item Schema block in Section 6.")
    for b_idx, block in enumerate(blocks, 1):
        try:
            items = json.loads(block)
        except json.JSONDecodeError as exc:
            errors.append(f"JSON Block #{b_idx} syntax error: {exc}")
            continue
        if not isinstance(items, list) or not items:
            errors.append(f"JSON Block #{b_idx} must be a non-empty list of Action Item objects.")
            continue
        for item in items:
            if not isinstance(item, dict):
                errors.append(f"JSON Block #{b_idx} contains a non-object entry: {str(item)[:40]}")
                continue
            tid = str(item.get("task_id", "UNKNOWN_ID"))
            json_ids.append(tid)
            missing = REQUIRED_JSON_KEYS - set(item)
            if missing:
                errors.append(f"Task '{tid}' in JSON is missing required keys: {', '.join(sorted(missing))}")
            check_item(item, tid, tr, errors, warnings, missing)

    # 4. cross-section consistency (tables <-> JSON)
    act_ids, tri_ids, dec = [], [], {}
    for header, rows in tables:
        for _, cells in rows:
            first = re.sub(r"[`*\s]", "", cells[0]) if cells else ""
            row_text = " ".join(cells)
            if re.fullmatch(r"ACT-\d+", first):
                act_ids.append(first)
            elif re.fullmatch(r"TRI-\d+", first):
                tri_ids.append(first)
            elif re.fullmatch(r"DEC-\d+", first):
                st = STATE_RE.search(row_text)
                dec.setdefault(first, set()).add(st.group(1) if st else "?")
    if act_ids and json_ids:
        if set(json_ids) - set(act_ids):
            errors.append("Dispatch JSON has tasks missing from the Section 3 table: "
                          + ", ".join(sorted(set(json_ids) - set(act_ids))))
        if set(act_ids) - set(json_ids):
            errors.append("Section 3 table has tasks missing from the dispatch JSON: "
                          + ", ".join(sorted(set(act_ids) - set(json_ids))))
    if len(set(json_ids)) != len(json_ids):
        errors.append("Duplicate task_id values in dispatch JSON.")
    leaked = set(json_ids) & set(tri_ids)
    if leaked:
        errors.append(f"[NEEDS-REVIEW] items must not appear in the dispatch JSON: {', '.join(sorted(leaked))}")
    for did, states in dec.items():
        if "OVERTURNED" in states and "ACTIVE" not in states:
            errors.append(f"Decision {did} is [OVERTURNED] but has no [ACTIVE] successor row.")

    # 5. verbatim quotes in tables (Section 2 / 3 / 4)
    if tr:
        for header, rows in tables:
            qcols = [i for i, h in enumerate(header) if "verbatim" in h.lower()]
            for lineno, cells in rows:
                cite = ts_window(" ".join(cells))
                for ci in qcols:
                    if ci >= len(cells):
                        continue
                    for q in re.findall(r'["\u201c]([^"\u201d]{12,})["\u201d]', cells[ci]):
                        report_quote(q, cite, tr, errors, warnings, where=f"line {lineno}")
    return list(dict.fromkeys(errors)), list(dict.fromkeys(warnings))


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate meeting-report.md structure, grounding, and JSON schema.")
    ap.add_argument("report_md", help="Path to meeting-report.md")
    ap.add_argument("--transcript-meta", help="parsed_meeting.json from parse_transcript.py (enables grounding checks)")
    ap.add_argument("--strict", action="store_true", help="treat warnings as errors")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    args = ap.parse_args()

    r_path = Path(args.report_md)
    if not r_path.exists():
        print(f"[FAIL] File not found: {r_path}", file=sys.stderr)
        return 1
    errors, warnings = validate_report(r_path, Path(args.transcript_meta) if args.transcript_meta else None)
    failed = bool(errors) or (args.strict and bool(warnings))

    if args.json:
        print(json.dumps({"passed": not failed, "errors": errors, "warnings": warnings}, indent=2, ensure_ascii=False))
        return 1 if failed else 0
    if errors:
        print(f"[FAIL] MEETING VALIDATION FAILED ({len(errors)} error(s), {len(warnings)} warning(s)):")
        for e in errors:
            print(f"  ERROR   - {e}")
    for w in warnings:
        print(f"  WARNING - {w}")
    if failed:
        return 1
    print(f"[PASS] MEETING VALIDATION PASSED: '{r_path}' conforms to Locate-then-Extract & Temporal Grounding rules"
          f"{' (' + str(len(warnings)) + ' warning(s))' if warnings else ''}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
