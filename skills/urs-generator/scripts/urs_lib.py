#!/usr/bin/env python3
"""urs_lib.py - one parser + one rule set for urs-generator (stdlib only).

validate_urs.py and render_urs.py both import this module, so the linter and
the renderer can never disagree about what a section, a story or an
acceptance criterion (AC) is.

Rule severities
  error : blocks hand-over (validate_urs.py exits 1)
  warn  : heuristic; reported, blocks only under --strict

Waivers (for the rare legitimate exception, e.g. a legacy system that really
is a named external constraint). Same line or the line above:
  <!-- urs-lint: ignore SRS-LEAK -- the client mandates the existing PostgreSQL ERP -->
A reason after "--" is mandatory, and every waiver is listed in the report.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# --------------------------------------------------------------------------
# Vocabulary (single source of truth; references/*.md describe, this enforces)
# --------------------------------------------------------------------------
SECTION_SPECS = {
    1: r"(?:introduction|pendahuluan)",
    2: r"(?:general\s+description|deskripsi\s+umum(?:\s+kebutuhan)?)",
    3: r"(?:user\s+requirements?\s+specifications?|spesifikasi\s+kebutuhan\s+pengguna)",
    4: r"(?:user-centric\s+non-functional\s+requirements?|kebutuhan\s+non-fungsional\s+pengguna)",
    5: r"(?:requirements?\s+traceability\s+matrix|matriks\s+keterlacakan\s+kebutuhan)",
}

SECTION_NAMES = {1: "Introduction", 2: "General Description", 3: "User Requirements Specification",
                 4: "User-Centric Non-Functional Requirements", 5: "Requirements Traceability Matrix"}

# Unambiguous solution-domain terms -> error
SRS_HARD = [
    r"sql", r"postgres(?:ql)?", r"mysql", r"mariadb", r"mongodb", r"redis", r"kafka",
    r"rabbitmq", r"varchar", r"uuid", r"primary key", r"foreign key", r"table schema",
    r"db table", r"database table", r"rest(?:ful)?\s+api", r"apis?", r"graphql", r"grpc",
    r"endpoints?", r"webhooks?", r"(?:json|xml)\s+payloads?", r"micro-?services?",
    r"cron(?:\s+jobs?)?", r"docker", r"kubernetes", r"k8s", r"redux", r"flutter", r"css",
    r"dom", r"state management", r"repository pattern", r"ssl", r"tls",
    r"http\s*(?:status\s*)?(?:code\s*)?\d{3}", r"status code\s*\d{3}",
]
SRS_HARD_RE = re.compile(r"(?<![\w/])(?:%s)(?!\w)|(?<!\w)/api/\S*" % "|".join(SRS_HARD), re.I)

# Words that are often technical but also valid business words -> warn
SRS_SOFT = [r"queries", r"query", r"controller", r"react", r"vue", r"angular", r"json", r"xml",
            r"boolean", r"database", r"server", r"backend", r"frontend", r"cache[ds]?"]
SRS_SOFT_RE = re.compile(r"(?<!\w)(?:%s)(?!\w)" % "|".join(SRS_SOFT), re.I)

VAGUE = [
    r"user[- ]friendly", r"seamless(?:ly)?", r"robust(?:ly|ness)?", r"asap", r"as soon as possible",
    r"fast(?:er|est)?", r"quick(?:ly|er|est)?", r"easy", r"easily", r"easier", r"intuitive(?:ly)?",
    r"secur(?:e|ed|ely|ing)", r"efficient(?:ly)?", r"appropriate(?:ly)?", r"optimal(?:ly)?",
    r"scalable", r"flexible", r"modern", r"reasonabl[ey]", r"adequate(?:ly)?",
    r"sufficient(?:ly)?", r"as needed", r"if possible", r"state[- ]of[- ]the[- ]art",
    r"best practices?", r"etc\.?", r"and so on", r"and/or",
    # Indonesian
    r"secepat mungkin", r"secepatnya", r"cepat", r"mudah(?: digunakan)?", r"aman", r"andal",
    r"efisien", r"memadai", r"sesuai kebutuhan", r"dll\.?", r"dsb\.?",
]
VAGUE_RE = re.compile(r"(?<!\w)(?:%s)(?!\w)" % "|".join(VAGUE), re.I)

FORBIDDEN_ROLE_TOKENS = {"developer", "api", "microservice", "backend", "frontend", "cron",
                         "scheduler", "dbms"}
FORBIDDEN_ROLE_LEAD = {"system", "database", "server", "application", "software", "service",
                       "module", "app", "sistem", "aplikasi"}
ALLOWED_ROLES = {"system administrator", "administrator sistem", "database administrator"}
GENERIC_ROLES = {"user", "users", "end user", "end-user", "pengguna"}

ATOM_RE = re.compile(r"(?<!\w)(?:and then|as well as|along with|in addition to|and|plus|&|"
                     r"serta|beserta|dan|sekaligus|maupun)(?!\w)", re.I)
LIST_RE = re.compile(r"[,;]|(?<!\w)(?:or|atau)(?!\w)", re.I)

# Trigger forms need "KEYWORD <condition>, <subject> SHALL ..."; the English article is optional so that
# Indonesian EARS lines ("Portal SHALL menetapkan ...") are valid. A trigger keyword without its comma is rejected.
EARS_TRIG_RE = re.compile(
    r"^(?:(?:WHERE|WHILE|WHEN|IF)\s+.+?,\s*)+(?:THEN\s+)?(?:[Tt]he\s+)?\S.*?\s+(SHALL|SHOULD|MAY|WILL)\s+\S")
EARS_UBI_RE = re.compile(
    r"^(?!(?:WHERE|WHILE|WHEN|IF|THEN)\b)(?:[Tt]he\s+)?\S.*?\s+(SHALL|SHOULD|MAY|WILL)\s+\S")
EARS_GENERIC_SUBJECT_RE = re.compile(r"\b(?:[Tt]he\s+system|[Ss]istem)\s+(?:SHALL|SHOULD|MAY)\b")

NUM_UNIT_RE = re.compile(
    r"(?<![\w.\-])\d+(?:[.,]\d+)?\s*(?:ms|milliseconds?|s|sec(?:onds?)?|min(?:utes?)?|hours?|days?|"
    r"weeks?|months?|%|percent|users?|attempts?|times|records?|rows?|items?|characters?|mb|gb|kb|tb|"
    r"detik|menit|jam|hari|kali|pengguna|karakter)(?!\w)", re.I)

PRONOUN_RE = re.compile(r"(?<!\w)(it|they|them|he|she|this)(?!\w)", re.I)
PASSIVE_RE = re.compile(r"(?<!\w)(?:is|are|was|were|been|be)\s+(?:\w+ly\s+)?\w+(?:ed|en)(?!\w)(?!\s+by\b)", re.I)

STORY_EN = re.compile(
    r"\bas\s+(?:an?|the)\s+(?P<role>.+?)\s*,?\s*\bi\s+want\s+to\s+(?P<means>.+?)\s*,?\s*"
    r"\bso\s+that\s+(?P<end>.+?)\s*\.?\s*$", re.I | re.S)
STORY_ID = re.compile(
    r"\bsebagai\s+(?:seorang\s+)?(?P<role>.+?)\s*,?\s*\bsaya\s+ingin\s+(?P<means>.+?)\s*,?\s*"
    r"\b(?:agar|supaya|sehingga|untuk\s+dapat)\s+(?P<end>.+?)\s*\.?\s*$", re.I | re.S)

FENCE_RE = re.compile(r"^\s*(```|~~~)")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
STORY_HDR_RE = re.compile(r"^(#{3,5})\s+\[((US|NFR)-(\d+))\]\s*(.*)$")
AC_LINE_RE = re.compile(r"^\s*(?:[-*+]\s+)?\**\s*(AC-(\d+)\.(\d+))(?!\d)")
FIELD_LINE_RE = re.compile(
    r"^\s*(?:[-*+]\s+)?\**\s*(EARS|Provenance|Source|Sources|Sumber|Rationale|Alasan|Dasar|"
    r"Acceptance Criteria|Kriteria Penerimaan)\b[^:\n]*:", re.I)
PROV_RE = re.compile(r"\[A([012])\s*:\s*([^\]]+)\]")
TBD_RE = re.compile(r"\[TBD\b[^\]]*\]", re.I)
INLINE_COMMENT_RE = re.compile(r"<!--.*?-->")
WAIVER_RE = re.compile(r"<!--\s*urs-lint:\s*ignore\s+([A-Za-z0-9_,\- ]+?)\s*(?:--\s*(.*?))?\s*-->")
CATEGORY_RE = re.compile(r"\[\s*(happy|negative|boundary|state|edge)[^\]]*\]", re.I)


# --------------------------------------------------------------------------
# Data model
# --------------------------------------------------------------------------
@dataclass
class Issue:
    code: str
    severity: str            # "error" | "warn"
    message: str
    line: int | None = None  # 1-based
    item: str | None = None  # e.g. "US-003"

    def __str__(self) -> str:
        where = " ".join(x for x in (f"[{self.item}]" if self.item else "",
                                     f"(line {self.line})" if self.line else "") if x)
        return f"{self.severity.upper():5} {self.code:<16} {where} {self.message}".replace("  ", " ")

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class AC:
    id: str
    line: int
    number: int
    text: str
    category: str | None = None


@dataclass
class Story:
    id: str
    kind: str                # "US" | "NFR"
    number: int
    title: str
    start: int               # 0-based line index of the heading
    end: int                 # exclusive
    role: str | None = None
    means: str | None = None
    end_clause: str | None = None
    ears: list = field(default_factory=list)       # [(line_idx, text)]
    prov_level: int | None = None
    prov_label: str | None = None
    source: str | None = None
    rationale: str | None = None
    has_tbd: bool = False
    acs: list = field(default_factory=list)


@dataclass
class Doc:
    lines: list
    meta: dict
    fm: list                 # bool mask: frontmatter lines
    fence: list              # bool mask: inside fenced code (fence lines included)
    comment: list            # bool mask: HTML comment lines
    headings: list          # [(idx, level, title)]
    sections: dict          # {n: (start_idx, end_idx)}
    stories: list
    waivers: dict           # {line_idx: set(codes)}
    waiver_log: list        # [(line_no, codes, reason)]
    issues_parse: list


# --------------------------------------------------------------------------
# Parsing
# --------------------------------------------------------------------------
def norm(s: str) -> str:
    return re.sub(r"[*`]", "", s)


def parse_doc(text: str) -> Doc:
    text = text.lstrip("\ufeff")
    lines = text.splitlines()
    n = len(lines)
    meta: dict = {}
    fm = [False] * n
    if n and lines[0].strip() == "---":
        for j in range(1, n):
            if lines[j].strip() == "---":
                for k in range(0, j + 1):
                    fm[k] = True
                for k in range(1, j):
                    m = re.match(r"^\s*([A-Za-z_][\w-]*)\s*:\s*(.*?)\s*$", lines[k])
                    if m:
                        meta[m.group(1)] = m.group(2).strip().strip("\"'")
                break

    fence = [False] * n
    in_f = False
    for i, ln in enumerate(lines):
        if fm[i]:
            continue
        if FENCE_RE.match(ln):
            fence[i] = True
            in_f = not in_f
        elif in_f:
            fence[i] = True

    comment = [False] * n
    in_c = False
    for i, ln in enumerate(lines):
        if fence[i] or fm[i]:
            continue
        s = ln.strip()
        if in_c:
            comment[i] = True
            if "-->" in s:
                in_c = False
        elif s.startswith("<!--"):
            comment[i] = True
            if "-->" not in s:
                in_c = True

    waivers: dict = {}
    waiver_log: list = []
    issues_parse: list = []
    for i, ln in enumerate(lines):
        if fm[i] or fence[i]:
            continue
        for m in WAIVER_RE.finditer(ln):
            codes = {c.strip().upper() for c in m.group(1).split(",") if c.strip()}
            reason = (m.group(2) or "").strip()
            if not reason:
                issues_parse.append(Issue("WAIVER-REASON", "error",
                                          "waiver has no reason; write `-- <why>` before `-->`", i + 1))
                continue
            for tgt in (i, i + 1):
                waivers.setdefault(tgt, set()).update(codes)
            waiver_log.append((i + 1, sorted(codes), reason))

    headings = []
    for i, ln in enumerate(lines):
        if fm[i] or fence[i] or comment[i]:
            continue
        m = HEADING_RE.match(ln)
        if m:
            headings.append((i, len(m.group(1)), m.group(2)))

    sections: dict = {}
    for i, lvl, title in headings:
        if lvl > 3:
            continue
        m = re.match(r"^\s*([1-5])\s*[.)]?\s+(.*)$", title)
        if not m:
            continue
        num = int(m.group(1))
        if num not in sections and re.match(SECTION_SPECS[num], m.group(2).strip(), re.I):
            sections[num] = (i, n)
    starts = sorted((v[0], k) for k, v in sections.items())
    for pos, (st, k) in enumerate(starts):
        sections[k] = (st, starts[pos + 1][0] if pos + 1 < len(starts) else n)

    stories = []
    for idx, (i, lvl, _title) in enumerate(headings):
        m = STORY_HDR_RE.match(lines[i])
        if not m:
            continue
        end = n
        for j, lvl2, _ in headings[idx + 1:]:
            if lvl2 <= lvl:
                end = j
                break
        st = Story(id=m.group(2), kind=m.group(3), number=int(m.group(4)),
                   title=m.group(5).strip(), start=i, end=end)
        _parse_story(lines, fence, st)
        stories.append(st)

    return Doc(lines, meta, fm, fence, comment, headings, sections, stories,
               waivers, waiver_log, issues_parse)


def _parse_story(lines, fence, st: Story) -> None:
    a, b = st.start + 1, st.end
    block = "\n".join(lines[st.start:st.end])

    # canonical sentence: the paragraph that holds "I want to" / "saya ingin"
    for i in range(a, b):
        if re.search(r"\bi\s+want\s+to\b|\bsaya\s+ingin\b", norm(lines[i]), re.I):
            s = e = i
            while s - 1 >= a and lines[s - 1].strip() and not re.match(r"\s*[-*+]\s", lines[s - 1]):
                s -= 1
            while (e + 1 < b and lines[e + 1].strip() and not re.match(r"\s*[-*+]\s", lines[e + 1])
                   and not AC_LINE_RE.match(lines[e + 1]) and not FIELD_LINE_RE.match(lines[e + 1])):
                e += 1
            para = " ".join(norm(x).strip() for x in lines[s:e + 1])
            m = STORY_EN.search(para) or STORY_ID.search(para)
            if m:
                st.role = m.group("role").strip(" ,")
                st.means = m.group("means").strip(" ,")
                st.end_clause = m.group("end").strip()
            break

    for i in range(a, b):
        if fence[i]:
            continue
        m = re.match(r"^\s*(?:[-*+]\s+)?\**\s*EARS[^:\n]*:\s*\**\s*(.+?)\s*$", lines[i], re.I)
        if m:
            st.ears.append((i, norm(m.group(1)).strip()))
        m = re.match(r"^\s*(?:[-*+]\s+)?\**\s*(?:Source|Sources|Sumber)\b[^:\n]*:\s*\**\s*(.*)$", lines[i], re.I)
        if m and st.source is None:
            st.source = norm(m.group(1)).strip()
        m = re.match(r"^\s*(?:[-*+]\s+)?\**\s*(?:Rationale|Alasan|Dasar)\b[^:\n]*:\s*\**\s*(.*)$", lines[i], re.I)
        if m and st.rationale is None:
            st.rationale = norm(m.group(1)).strip()

    pm = PROV_RE.search(block)
    if pm:
        st.prov_level, st.prov_label = int(pm.group(1)), pm.group(2).strip()
    st.has_tbd = bool(TBD_RE.search(block))

    cur = None
    for i in range(a, b):
        ln = lines[i]
        m = AC_LINE_RE.match(ln)
        if m:
            cur = AC(id=m.group(1), line=i + 1, number=int(m.group(2)), text=ln)
            st.acs.append(cur)
            continue
        if cur and not fence[i] and FIELD_LINE_RE.match(ln):
            cur = None
        if cur:
            cur.text += "\n" + ln
    for ac in st.acs:
        cm = CATEGORY_RE.search(ac.text)
        ac.category = cm.group(1).lower() if cm else None


# --------------------------------------------------------------------------
# Linting
# --------------------------------------------------------------------------
def _normalise_role(role: str) -> str:
    r = norm(role).strip().lower()
    r = re.sub(r"^(?:an?|the|seorang)\s+", "", r)
    return re.sub(r"\s+", " ", r)


def lint(doc: Doc, evidence_ids: set | None = None) -> list:
    issues: list = list(doc.issues_parse)
    L = doc.lines

    def waived(line_idx: int, code: str) -> bool:
        return code in doc.waivers.get(line_idx, ())

    def add(code, sev, msg, line_idx=None, item=None):
        if line_idx is not None and waived(line_idx, code):
            return
        issues.append(Issue(code, sev, msg, None if line_idx is None else line_idx + 1, item))

    # ---- structure -------------------------------------------------------
    for num, name in SECTION_NAMES.items():
        if num not in doc.sections:
            add("STRUCT", "error", f"Mandatory section {num} missing (expected a heading like `## {num}. {name}`).")
    present = [doc.sections[k][0] for k in sorted(doc.sections)]
    if present != sorted(present):
        add("STRUCT", "error", "Sections 1-5 are present but out of order.")
    if not doc.meta.get("project_name"):
        add("META", "warn", "Frontmatter `project_name:` missing (used as the document title).")

    # ---- line-level rules ------------------------------------------------
    for i, raw in enumerate(L):
        if doc.fm[i] or doc.comment[i]:
            continue
        text = INLINE_COMMENT_RE.sub("", raw)
        for m in SRS_HARD_RE.finditer(text):
            add("SRS-LEAK", "error", f"solution-domain term `{m.group(0).strip()}`: {raw.strip()[:110]}", i)
            break
        else:
            m = SRS_SOFT_RE.search(text)
            if m:
                add("SRS-SOFT", "warn", f"possibly technical word `{m.group(0)}` (ok only as business language): "
                                        f"{raw.strip()[:90]}", i)
        m = VAGUE_RE.search(text)
        if m:
            add("AMBIGUOUS", "error", f"vague term `{m.group(0)}`; replace with a measurable value or "
                                      f"[TBD]: {raw.strip()[:90]}", i)
        no_code = re.sub(r"`[^`]*`", "", text)
        pm = re.search(r"<(Product\s+name|Role|YYYY-MM-DD|action|state|value|trigger|system|outcome|feature|name|number|unit|source|actor|metric|title|reason)>", no_code, re.I)
        if pm:
            add("PLACEHOLDER", "error", f"unreplaced template placeholder `{pm.group(0)}`: {raw.strip()[:90]}", i)

    # ---- document-level story rules --------------------------------------
    stories = doc.stories
    if not any(s.kind == "US" for s in stories):
        add("CONTENT", "error", "No user story headings like `#### [US-001] Title` found.")
    seen: dict = {}
    for s in stories:
        if s.id in seen:
            add("DUP-ID", "error", f"{s.id} is declared twice (lines {seen[s.id]} and {s.start + 1}).", s.start, s.id)
        seen.setdefault(s.id, s.start + 1)

    sec2 = ""
    if 2 in doc.sections:
        a, b = doc.sections[2]
        # Scope actor lookup strictly to subsection 2.1 (Actors), stopping at the next ### heading.
        sub_start = None
        sub_end = b
        for idx in range(a, b):
            ln = L[idx].strip()
            if re.match(r"^###\s+2\.1\b", ln):
                sub_start = idx
                continue
            if sub_start is not None and re.match(r"^###\s+", ln):
                sub_end = idx
                break
        if sub_start is not None:
            sec2 = " ".join(L[sub_start:sub_end]).lower()
        else:
            sec2 = " ".join(L[a:b]).lower()

    sig: dict = {}
    for s in stories:
        _lint_story(doc, s, add, sec2, evidence_ids, sig)

    nfr_count = sum(1 for s in stories if s.kind == "NFR")
    if 4 in doc.sections and nfr_count == 0:
        add("NFR-EMPTY", "warn", "Section 4 has no `#### [NFR-001]` blocks. Performance, availability, "
                                 "accessibility and localisation needs usually exist; capture them or state why none.")

    # ---- traceability matrix --------------------------------------------
    if 5 in doc.sections:
        a, b = doc.sections[5]
        rtm_ids = set(re.findall(r"\b(?:US|NFR)-\d+\b", "\n".join(L[a:b])))
        for s in stories:
            if s.id not in rtm_ids:
                add("RTM", "error", f"{s.id} is not listed in Section 5 (traceability matrix).", None, s.id)
        for rid in sorted(rtm_ids - {s.id for s in stories}):
            add("RTM", "error", f"Section 5 lists {rid}, which does not exist in Sections 3-4.")
    return issues


def _lint_story(doc, s: Story, add, sec2: str, evidence_ids, sig: dict) -> None:
    L = doc.lines
    h = s.start

    def ac_lines():
        return [(ac.line - 1, ac.text) for ac in s.acs]

    # -- User story sentence (QUS) ------------------------------------------
    if s.kind == "US":
        if not (s.role and s.means and s.end_clause):
            add("QUS-WELLFORMED", "error", "Could not parse `As a <role>, I want to <action>, so that <value>.` "
                                           "(Indonesian: `Sebagai <peran>, saya ingin <aksi>, agar <nilai>.`)", h, s.id)
        else:
            role = _normalise_role(s.role)
            words = set(re.findall(r"[a-z]+", role))
            bad = (role in (FORBIDDEN_ROLE_LEAD | {"database", "the system"})
                   or (role not in ALLOWED_ROLES and role.split()[0] in FORBIDDEN_ROLE_LEAD and len(words) <= 2)
                   or bool(words & FORBIDDEN_ROLE_TOKENS))
            if bad and role not in ALLOWED_ROLES:
                add("NON-USER-ROLE", "error", f"actor `{s.role}` is a component or developer role; name the "
                                              f"human role or external business system that benefits.", h, s.id)
            elif role in GENERIC_ROLES:
                add("GENERIC-ROLE", "warn", f"actor `{s.role}` is too generic; name the specific operational role.", h, s.id)
            if sec2 and role not in sec2 and not bad:
                add("ACTOR-UNDECLARED", "error", f"actor `{s.role}` is not declared in Section 2 (Actors).", h, s.id)

            clean = re.sub(r'"[^"]*"|\u201c[^\u201d]*\u201d|`[^`]*`', " ", s.means)
            m = ATOM_RE.search(clean)
            if m:
                add("QUS-ATOMICITY", "error", f"'I want to' clause joins two actions with `{m.group(0)}` "
                                              f"({s.means[:80]}). Split into two stories, or quote an entity name "
                                              f"such as \"Terms and Conditions\".", h, s.id)
            elif LIST_RE.search(clean):
                add("QUS-LIST", "warn", f"'I want to' clause contains a list/choice ({s.means[:80]}); "
                                        f"check it is a single capability.", h, s.id)
            if ATOM_RE.search(re.sub(r'"[^"]*"|`[^`]*`', " ", s.end_clause)):
                add("END-CLAUSE-DEP", "warn", "'so that' clause lists more than one benefit; make sure no hidden "
                                              "extra capability is smuggled into it.", h, s.id)
            key = (role, re.sub(r"\W+", " ", s.means.lower()).strip())
            if key in sig:
                add("QUS-UNIQUE", "warn", f"duplicates {sig[key]} (same role and action).", h, s.id)
            sig.setdefault(key, s.id)

    # -- EARS ---------------------------------------------------------------
    if not s.ears:
        add("EARS", "error", "No EARS statement. Add a line `- **EARS:** WHEN <trigger>, the <Product> SHALL <action>.`", h, s.id)
    for li, t in s.ears:
        m = EARS_TRIG_RE.match(t) or EARS_UBI_RE.match(t)
        if not m:
            add("EARS", "error", f"does not follow an EARS pattern (WHEN/WHILE/IF-THEN/WHERE/ubiquitous): {t[:90]}", li, s.id)
        elif m.group(1) == "WILL":
            add("NORMATIVE", "error", "WILL states a fact, not a testable requirement; use SHALL (mandatory), "
                                      "SHOULD or MAY.", li, s.id)
        elif EARS_GENERIC_SUBJECT_RE.search(t):
            add("EARS-SUBJECT", "warn", "subject is the generic word 'system'; use the product or external "
                                        "system name from Section 1.", li, s.id)
        if s.kind == "NFR" and not (re.search(r"\d", t) or TBD_RE.search(t)):
            add("NFR-MEASURE", "error", "non-functional statement has no measurable value; add a number with a "
                                        "unit or mark `[TBD: ...]` with [A0].", li, s.id)

    # -- Provenance ----------------------------------------------------------
    if s.prov_level is None:
        add("PROVENANCE", "error", "Missing provenance tag `[A0: Candidate Observation]`, "
                                   "`[A1: Inferred Domain Rule]` or `[A2: Verified Source]`.", h, s.id)
    else:
        if s.has_tbd and s.prov_level != 0:
            add("TBD-PROV", "error", f"contains [TBD] but is tagged A{s.prov_level}; TBD items must be A0 "
                                     f"(split the unknown metric out, or downgrade the story).", h, s.id)
        if s.prov_level == 2 and not s.source:
            add("SOURCE", "error", "A2 requires a `Source:` line citing the evidence (e.g. `Source: E-004`).", h, s.id)
        if s.prov_level == 1 and not s.rationale:
            add("SOURCE", "error", "A1 requires a `Rationale:` line explaining the domain rule it was inferred from.", h, s.id)
        if evidence_ids is not None:
            cited = set(re.findall(r"\bE-\d+\b", s.source or ""))
            if s.prov_level == 2 and not cited:
                add("SOURCE", "error", "A2 must cite at least one evidence id (E-###) from the evidence file.", h, s.id)
            for e in sorted(cited - evidence_ids):
                add("SOURCE", "error", f"cites {e}, which is not in the evidence file.", h, s.id)

    # -- Numbers without grounding (anti-pattern 1) ----------------------------
    if s.prov_level in (0, 1) and not s.has_tbd:
        scope = [t for _, t in s.ears] + [t for _, t in ac_lines()]
        for t in scope:
            m = NUM_UNIT_RE.search(re.sub(r"AC-\d+\.\d+", "", t))
            if m:
                add("NUMBER-GROUNDING", "warn", f"number `{m.group(0)}` in an A{s.prov_level} story with no source; "
                                                f"cite evidence (A2) or mark it `[TBD: ...]`.", h, s.id)
                break

    # -- Pronouns / passive voice (anti-pattern 7) -------------------------------
    scope = [(li, t) for li, t in s.ears] + [(ln - 1, t) for ln, t in [(a.line, a.text) for a in s.acs]]
    for li, t in scope:
        flat = re.sub(r"\[[^\]]*\]|`[^`]*`|\"[^\"]*\"|\u201c[^\u201d]*\u201d", " ", t)
        flat = re.sub(r"\bso that\b|\bsuch that\b", " ", flat, flags=re.I)
        m = PRONOUN_RE.search(flat)
        if m:
            add("PRONOUN", "warn", f"vague pronoun `{m.group(0)}`; name the actor or object.", li, s.id)
        elif PASSIVE_RE.search(flat):
            add("PASSIVE", "warn", f"passive voice hides who acts: `{PASSIVE_RE.search(flat).group(0)}`.", li, s.id)

    # -- Acceptance criteria ----------------------------------------------------
    if s.kind == "US":
        ids = [a.id for a in s.acs]
        for dup in sorted({i for i in ids if ids.count(i) > 1}):
            add("AC-ID", "error", f"{dup} appears more than once.", h, s.id)
        for a in s.acs:
            if a.number != s.number:
                add("AC-ID", "error", f"{a.id} belongs to US-{a.number:03d} but sits under {s.id}.", a.line - 1, s.id)
        n = len(set(ids))
        if n < 3 or n > 7:
            add("AC-COUNT", "error", f"has {n} acceptance criteria; need 3 to 7.", h, s.id)
        cats = {a.category for a in s.acs if a.category}
        missing = []
        if "happy" not in cats:
            missing.append("[Happy]")
        if "negative" not in cats:
            missing.append("[Negative]")
        if not cats & {"boundary", "state", "edge"}:
            missing.append("[Boundary] or [State]/[Edge]")
        if s.acs and missing:
            add("AC-CATEGORY", "error", "ACs must be tagged and cover: " + ", ".join(missing) +
                                        ". Tag each AC like `**AC-001.2** [Negative] Given ...`.", h, s.id)
        for a in s.acs:
            t = a.text.lower()
            has_outcome = re.search(r"(?<!\w)(then|maka)(?!\w)", t)
            has_ctx = re.search(r"(?<!\w)(given|when|if|jika|ketika|diberikan|apabila)(?!\w)", t)
            if not (has_outcome and has_ctx):
                add("AC-GHERKIN", "error", f"{a.id} is not Given/When/Then (or IF/WHEN ... THEN) formatted.", a.line - 1, s.id)


# --------------------------------------------------------------------------
# Summary for hand-over (Step 7)
# --------------------------------------------------------------------------
def summarize(doc: Doc, issues: list) -> dict:
    prov = {"A0": 0, "A1": 0, "A2": 0, "missing": 0}
    open_items = []
    for s in doc.stories:
        if s.prov_level is None:
            prov["missing"] += 1
        else:
            prov[f"A{s.prov_level}"] += 1
        if s.prov_level == 0 or s.has_tbd:
            open_items.append({"id": s.id, "title": s.title, "level": f"A{s.prov_level}" if s.prov_level is not None else None,
                               "tbd": s.has_tbd})
    return {
        "project": doc.meta.get("project_name", ""),
        "user_stories": sum(1 for s in doc.stories if s.kind == "US"),
        "nfrs": sum(1 for s in doc.stories if s.kind == "NFR"),
        "acceptance_criteria": sum(len(s.acs) for s in doc.stories),
        "provenance": prov,
        "open_items": open_items,
        "errors": sum(1 for i in issues if i.severity == "error"),
        "warnings": sum(1 for i in issues if i.severity == "warn"),
        "waivers": [{"line": ln, "codes": c, "reason": r} for ln, c, r in doc.waiver_log],
    }
