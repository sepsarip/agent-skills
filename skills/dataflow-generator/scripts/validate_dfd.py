#!/usr/bin/env python3
"""
validate_dfd.py - deterministic linter for DFD specifications (Level 0 / Level 1).

It checks the things a language model is bad at verifying by eye: graph topology,
agreement between the Mermaid diagrams and the machine-readable flow registries,
cross-section consistency (dictionary / stores / CRUD / STRIDE / traceability) and
the xDECAF security invariants.

Usage:
    python validate_dfd.py DFD.md [--urs URS.md|dir] [--strict] [--ignore CODE ...]
                                  [--json] [--quiet]
    python validate_dfd.py --list-rules [--markdown]

Exit codes: 0 = no errors (and no warnings when --strict), 1 = findings block
delivery, 2 = usage / IO problem.

Every finding has a stable CODE (see `--list-rules` or references/validator-rules.md)
and a short "fix" hint. Findings are ERROR (must fix) or WARN (judgement call; fix it
or leave it and say why). Python 3.8+, standard library only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

# --------------------------------------------------------------------------- #
# Rule catalogue: code -> (severity, what it catches, default fix hint)
# --------------------------------------------------------------------------- #
RULES: Dict[str, Tuple[str, str, str]] = {
    # structure
    "STRUCT-SECTION": ("ERROR", "A mandatory numbered section is missing.",
                       "Add the section using the exact heading from assets/dfd-template.md."),
    "STRUCT-PLACEHOLDER": ("ERROR", "A {{placeholder}} token from the template was left in the document.",
                           "Replace every {{...}} token with real content."),
    "STRUCT-FRONTMATTER": ("WARN", "YAML front matter or project_name is missing.",
                           "Keep the front matter block from the template; the dashboard title uses it."),
    # mermaid
    "MERMAID-COUNT": ("ERROR", "Section 2 or Section 3 has no Mermaid diagram.",
                      "Add a ```mermaid block to the section (Level 0 in 2.1, Level 1 in 3.1)."),
    "MERMAID-BIDIR": ("ERROR", "A bi-directional arrow was used.",
                      "Split into two single-direction edges: a request flow and a response flow, each with its own DF-XX."),
    "MERMAID-UNDIRECTED": ("ERROR", "An undirected link (---) was used.",
                           "Use `-->` and label it with the payload."),
    "MERMAID-UNLABELED": ("ERROR", "An edge has no payload label (or is chained / unparseable).",
                          'Write each edge as `SRC -->|"DF-XX: Payload Name"| TGT`, one edge per line.'),
    "MERMAID-DFID": ("ERROR", "An edge label is not of the form `DF-XX: Payload Name`.",
                     'Prefix the payload with its flow ID: `|"DF-07: Stored Credential Hash"|`.'),
    "MERMAID-NODE-ID": ("WARN", "A diagram node has no quoted label starting with its canonical ID.",
                        'Define nodes as `ID["ACT-01: Customer"]`, `ID(("P1.0: Verb Object"))`, `ID[("DS-01: Store Name")]`.'),
    "MERMAID-DRIFT": ("ERROR", "The diagram and the flow registry table disagree.",
                      "Treat the registry table as the source of truth, redraw the diagram from it (or fix the table if the diagram is right)."),
    # tables
    "TABLE-MISSING": ("ERROR", "A machine-validated table (or its marker comment) is missing.",
                      "Add the `<!-- LINTER_TABLE:... -->` marker directly above the table, as in the template."),
    "TABLE-ROW": ("ERROR", "A registry row has fewer than 6 columns.",
                  "Columns: Flow ID | Source ID | Source Type | Target ID | Target Type | Payload | (Crosses TB / Epic)."),
    "TABLE-TYPE": ("ERROR", "Node type is not one of EE, P, DS.", "Use EE (external entity), P (process) or DS (data store)."),
    "TABLE-ID": ("ERROR", "Flow ID is not of the form DF-XX.", "Number flows DF-01, DF-02, ..."),
    "TABLE-ID-PREFIX": ("ERROR", "A node ID does not match its declared type.",
                        "EE -> ACT-XX, P -> P0 / Px.0, DS -> DS-XX."),
    "TABLE-DUP-ID": ("ERROR", "The same flow ID appears twice in one registry.", "Give every flow a unique DF-XX."),
    # level rules
    "L0-SINGLE-PROCESS": ("ERROR", "The context diagram has a process other than P0.",
                          "Level 0 has exactly one process, P0, and nothing inside it."),
    "L0-NO-STORE": ("ERROR", "The context diagram contains a data store.", "Data stores are internal; they appear from Level 1 down."),
    "L1-PROCESS-ID": ("ERROR", "A Level 1 process is not numbered Px.0 (or is P0).", "Number Level 1 processes P1.0, P2.0, ..."),
    # topology
    "TOPO-BYPASS": ("ERROR", "Illegal direct flow (EE->EE, DS->DS, EE<->DS).",
                    "Route the flow through a process (e.g. a validation/recording process)."),
    "TOPO-BLACKHOLE": ("ERROR", "Process consumes data but emits nothing.", "Add the output flow (response, store write, or downstream process)."),
    "TOPO-MIRACLE": ("ERROR", "Process emits data but consumes nothing.", "Add the triggering input (actor request, store read, or upstream process)."),
    "TOPO-DS-ORPHAN": ("ERROR", "A data store has no flows at all.", "Connect it to the processes that read/write it, or delete it."),
    "TOPO-DS-NEVER-READ": ("WARN", "A data store is written but never read.",
                           "Add the read flow, or confirm it is a write-only sink (audit logs are exempt by name)."),
    "TOPO-DS-NEVER-WRITTEN": ("WARN", "A data store is read but never written.",
                              "Add the maintenance/ingest flow that populates it, or document it as externally seeded."),
    "TOPO-EE-ORPHAN": ("WARN", "An external entity in Section 1 has no Level 0 flows.", "Remove the actor or add its flows."),
    "TOPO-P-COUNT-HIGH": ("ERROR", "More than 9 Level 1 processes (7±2).", "Merge closely coupled epics into one process."),
    "TOPO-P-COUNT-LOW": ("WARN", "Fewer than 5 Level 1 processes.",
                         "Fine for small systems - do not pad. Suppress with --ignore TOPO-P-COUNT-LOW."),
    "BALANCE-MISSING": ("ERROR", "A Level 0 external flow is absent from Level 1.", "Draw it at Level 1 with the same DF-XX, entity and payload."),
    "BALANCE-ORPHAN": ("ERROR", "A Level 1 external flow is not declared in Level 0.", "Add it to Level 0, or make it internal."),
    "ENTITY-UNDEFINED": ("ERROR", "A flow references an actor missing from Section 1.", "Add the actor to Section 1."),
    "ENTITY-FLOWS-MISMATCH": ("ERROR", "Section 1 inbound/outbound flow lists disagree with the Level 0 registry.",
                              "Regenerate the entity's flow lists from the Level 0 registry."),
    "PROC-TABLE-MISSING": ("WARN", "Section 3.3 process sufficiency table is missing or incomplete.",
                           "List every Level 1 process with its inbound and outbound flow IDs."),
    "PROC-TABLE-MISMATCH": ("ERROR", "Section 3.3 flow lists disagree with the Level 1 registry.", "Regenerate them from the registry."),
    "GREY-HOLE": ("WARN", "An output attribute cannot be derived from the process inputs.",
                  "Add the missing input flow/attribute, or mark the output attribute `(Type, generated)` / `(Type, derived)` in the dictionary."),
    # naming
    "NAMING-FLOW": ("ERROR", "A data flow name contains a verb or control flag.", "Use a pure noun phrase, e.g. `Login Credentials`."),
    "NAMING-FLOW-VERB": ("WARN", "A data flow name starts with a verb.", "Use a noun phrase."),
    "NAMING-PROCESS": ("WARN", "A process name does not look like Active Verb + Object.", "e.g. `Verify User Credentials`."),
    "NAMING-STORE": ("WARN", "A data store name contains a verb.", "Use a noun phrase, e.g. `Order Repository`."),
    # dictionary / stores
    "DICT-MISSING": ("ERROR", "A flow in a registry has no Data Dictionary row.", "Add the flow to Section 4."),
    "DICT-NAME-MISMATCH": ("ERROR", "Dictionary payload name differs from the registry.", "Use identical names everywhere."),
    "DICT-LABEL": ("ERROR", "A flow or store has no valid sensitivity label.",
                   "Use at least one of $Public, $Internal, $Confidential, $PII, $Credentials."),
    "DICT-ORPHAN": ("WARN", "A dictionary row is not used by any registry.", "Remove it or add the flow."),
    "DICT-ATTRS": ("WARN", "A dictionary row has no attributes.", "List attributes as `name (Type)`."),
    "STORE-MISSING": ("ERROR", "A data store used in the registry is not in Section 5.", "Add it to Section 5."),
    "STORE-CRUD": ("ERROR", "CRUD matrix disagrees with the flows.",
                   "R = a DS->P flow exists; C/U/D = a P->DS flow exists. Make both views agree."),
    # security
    "SEC-RULE1": ("ERROR", "xDECAF rule 1: $PII/$Credentials stored without stated encryption.",
                  "State the encryption at rest (e.g. `AES-256 at rest [ASSUMPTION]`)."),
    "SEC-RULE2": ("ERROR", "xDECAF rule 2: $Credentials flows to an external entity without tokenization.",
                  "Send a token/hash/session artefact instead and say so in the dictionary attributes."),
    "SEC-LABEL-PROPAGATION": ("ERROR", "A store holds data more sensitive than its label.",
                              "Give the store every sensitive label carried by its incoming flows."),
    "SEC-STRIDE-COVERAGE": ("ERROR", "A boundary-crossing flow has no STRIDE row.",
                            "Add a row to 6.2 for each missing flow (rows may group several flow IDs)."),
    "SEC-STRIDE-UNKNOWN": ("ERROR", "The STRIDE table references a flow that does not exist.", "Fix the flow ID."),
    "SEC-STRIDE-CATEGORY": ("ERROR", "A STRIDE row names no STRIDE category.", "Use S, T, R, I, D, E."),
    "SEC-STRIDE-EXPECTED": ("WARN", "STRIDE row omits a category normally implied by the flow.",
                            "Entity->process flows imply S; sensitive payloads imply I. Add it or justify."),
    "SEC-STRIDE-MITIGATION": ("ERROR", "A STRIDE row has no mitigation.", "State the control (tag unstated ones [ASSUMPTION])."),
    "SEC-NO-AUDIT-STORE": ("WARN", "Processes write state but no audit/log store exists (Repudiation).",
                           "Add an append-only audit log store written by an audit process."),
    # traceability
    "TRACE-MISSING": ("ERROR", "Section 7 traceability table is missing.", "Add the table."),
    "TRACE-REF": ("ERROR", "Section 7 references an ID that does not exist.", "Fix the ID."),
    "TRACE-PROCESS-ORPHAN": ("ERROR", "A Level 1 process is not traced to any user story.",
                             "Trace it to a story, or remove it (no requirement justifies it)."),
    "TRACE-FLOW-ORPHAN": ("WARN", "A flow is not referenced in Section 7.", "Add it to the story it serves."),
    "TRACE-STORE-ORPHAN": ("WARN", "A data store is not referenced in Section 7.", "Add it to the story it serves."),
    "TRACE-URS-UNCOVERED": ("ERROR", "A URS user story is absent from Section 7.", "Trace the story to its process(es)."),
    "TRACE-URS-UNKNOWN": ("WARN", "Section 7 cites a story that is not in the URS.", "Fix the ID or the URS path."),
    "TRACE-EPIC-UNMAPPED": ("WARN", "A URS epic is not mapped to any process.", "Map it or record why it has no data flow."),
}

REQUIRED_SECTIONS = {
    1: "External Entities Mapping",
    2: "Context Diagram",
    3: "DFD Level 1 Decomposition",
    4: "Data Dictionary",
    5: "Data Store Specification",
    6: "Trust Boundaries",
    7: "Bidirectional Requirements Traceability",
}

SENS_LABELS = ("Public", "Internal", "Confidential", "PII", "Credentials")
SENSITIVE = {"Confidential", "PII", "Credentials"}
FORBIDDEN_PAYLOAD_WORDS = [r"\bsend\b", r"\bcreate\b", r"\bvalidate\b", r"\bprocess\b",
                           r"\btrue/false\b", r"\bboolean flag\b"]
# Only verbs that are (almost) never nouns, so the warning stays precise. Ambiguous words
# ("update", "check", "store", "delete", "request", "report") are deliberately absent:
# "Update Acknowledgement" and "Order Request" are perfectly good noun phrases.
LEADING_VERBS = {"send", "create", "validate", "get", "fetch", "notify", "generate", "retrieve",
                 "submit", "verify", "read", "write", "save"}
NOUNISH_PROCESS_HEADS = {"user", "customer", "data", "database", "system", "module", "service",
                         "application", "manager", "handler"}
NOUN_SUFFIXES = ("ing", "tion", "sion", "ment", "ness", "ity")
STRIDE_TOKENS = {"S": "S", "T": "T", "R": "R", "I": "I", "ID": "I", "D": "D", "DOS": "D", "E": "E", "EOP": "E"}
TYPES = {"EE", "P", "DS"}
ID_BY_TYPE = {"EE": r"ACT-\d+", "P": r"P\d+(?:\.\d+)?", "DS": r"DS-\d+"}
CANON_RE = re.compile(r"^\s*(ACT-\d+|DS-\d+|P\d+(?:\.\d+)?)\b")


# --------------------------------------------------------------------------- #
# Data containers
# --------------------------------------------------------------------------- #
@dataclass
class Finding:
    code: str
    severity: str
    where: str
    message: str
    fix: str = ""

    def as_dict(self) -> dict:
        return {"code": self.code, "severity": self.severity, "where": self.where,
                "message": self.message, "fix": self.fix}


@dataclass
class Report:
    findings: List[Finding] = field(default_factory=list)
    stats: Dict[str, int] = field(default_factory=dict)
    assumptions: List[str] = field(default_factory=list)

    def add(self, code: str, where: str, message: str, fix: Optional[str] = None) -> None:
        sev, _, default_fix = RULES[code]
        self.findings.append(Finding(code, sev, where, message, fix if fix is not None else default_fix))

    @property
    def errors(self) -> List[Finding]:
        return [f for f in self.findings if f.severity == "ERROR"]

    @property
    def warnings(self) -> List[Finding]:
        return [f for f in self.findings if f.severity == "WARN"]

    def drop(self, ignored: List[str]) -> None:
        if ignored:
            self.findings = [f for f in self.findings if not any(f.code.startswith(i) for i in ignored)]


@dataclass
class Table:
    marker: Optional[str]
    headers: List[str]
    rows: List[List[str]]

    def col(self, *needles: str) -> Optional[int]:
        for i, h in enumerate(self.headers):
            hl = h.lower()
            if any(n in hl for n in needles):
                return i
        return None


@dataclass
class Flow:
    id: str
    src: str
    src_type: str
    tgt: str
    tgt_type: str
    payload: str


# --------------------------------------------------------------------------- #
# Markdown helpers
# --------------------------------------------------------------------------- #
def split_cells(line: str) -> List[str]:
    inner = line.strip()[1:-1]
    cells = re.split(r"(?<!\\)\|", inner)
    return [c.replace("\\|", "|").strip().strip("`*").strip() for c in cells]


def parse_tables(text: str) -> List[Table]:
    tables: List[Table] = []
    marker: Optional[str] = None
    block: List[str] = []

    def flush() -> None:
        nonlocal block, marker
        if len(block) >= 2:
            rows = [split_cells(l) for l in block if not re.match(r"^\|[\s\-:|]+\|$", l.strip())]
            if rows:
                tables.append(Table(marker, rows[0], rows[1:]))
                marker = None
        block = []

    for line in text.splitlines():
        s = line.strip()
        m = re.match(r"<!--\s*LINTER_TABLE:(\w+)\s*-->", s)
        if m:
            flush()
            marker = m.group(1)
            continue
        if s.startswith("|") and s.endswith("|"):
            block.append(s)
        else:
            flush()
            if s and not s.startswith("<!--"):
                marker = None  # a marker only binds to a table that follows it directly
    flush()
    return tables


def split_sections(md: str) -> Dict[int, str]:
    heads = [(m.start(), m.end(), int(m.group(2)))
             for m in re.finditer(r"^(#{1,3})\s*([1-7])\.\s+.+$", md, re.M)]
    out: Dict[int, str] = {}
    for i, (_, end, n) in enumerate(heads):
        nxt = heads[i + 1][0] if i + 1 < len(heads) else len(md)
        out.setdefault(n, md[end:nxt])
    return out


def find_table(tables: List[Table], *header_needles: str) -> Optional[Table]:
    for t in tables:
        if t.col(*header_needles) is not None:
            return t
    return None


def cell(row: List[str], idx: Optional[int]) -> str:
    return row[idx] if idx is not None and idx < len(row) else ""


def df_ids(text: str) -> List[str]:
    return re.findall(r"DF-\d+", text)


def labels_in(text: str) -> Set[str]:
    return set(re.findall(r"\$(Public|Internal|Confidential|PII|Credentials)\b", text))


# --------------------------------------------------------------------------- #
# Mermaid parsing
# --------------------------------------------------------------------------- #
_OPEN = r"(?:\(\(|\[\(|\[\[|\(\[|\[|\(|\{)"
_CLOSE = r"(?:\)\)|\)\]|\]\]|\]\)|\]|\)|\})"
NODE_RE = re.compile(r"(?<![\w.-])([A-Za-z_]\w*)\s*" + _OPEN + r'\s*"([^"]*)"\s*' + _CLOSE)
EDGE_A = re.compile(r'^\s*([A-Za-z_]\w*)\s*(?:-->|==>|-\.->)\s*(?:\|\s*"?(.*?)"?\s*\|)?\s*([A-Za-z_]\w*)\s*;?\s*$')
EDGE_B = re.compile(r'^\s*([A-Za-z_]\w*)\s*(?:--|==)\s*"?([^"]*?)"?\s*(?:-->|==>)\s*([A-Za-z_]\w*)\s*;?\s*$')
SKIP_LINE = re.compile(r"^\s*(?:flowchart|graph|subgraph|end|classDef|class|style|linkStyle|direction|click)\b|^\s*%%", re.I)


@dataclass
class MermaidResult:
    nodes: Dict[str, str] = field(default_factory=dict)  # mermaid id -> label
    edges: List[Tuple[str, str, Optional[str], str]] = field(default_factory=list)  # src, tgt, label, raw
    issues: List[Tuple[str, str]] = field(default_factory=list)  # (code, raw line)


def parse_mermaid(block: str) -> MermaidResult:
    res = MermaidResult()
    for raw in block.splitlines():
        line = raw.strip()
        if not line:
            continue
        if re.match(r"^\s*subgraph\b", line):
            continue
        for m in NODE_RE.finditer(line):
            res.nodes[m.group(1)] = m.group(2)
        if SKIP_LINE.match(line):
            continue
        bare = NODE_RE.sub(lambda m: m.group(1), line)
        if re.search(r"<-->|<--|<==>|<->", bare):
            res.issues.append(("MERMAID-BIDIR", line))
            continue
        if re.search(r"(?<!-)---(?!-|>)|-\.-(?!>)", bare):
            res.issues.append(("MERMAID-UNDIRECTED", line))
            continue
        m = EDGE_A.match(bare) or EDGE_B.match(bare)
        if m:
            res.edges.append((m.group(1), m.group(3), (m.group(2) or "").strip() or None, line))
        elif "-->" in bare or "==>" in bare:
            res.issues.append(("MERMAID-UNLABELED", line))
    return res


def mermaid_blocks(text: str) -> List[str]:
    return re.findall(r"```mermaid\n(.*?)```", text, re.S)


def canon(label: str) -> Optional[str]:
    m = CANON_RE.match(label or "")
    return m.group(1) if m else None


# --------------------------------------------------------------------------- #
# Registry parsing
# --------------------------------------------------------------------------- #
def parse_flows(tbl: Table, level: str, rep: Report) -> List[Flow]:
    flows: List[Flow] = []
    seen: Set[str] = set()
    for i, r in enumerate(tbl.rows, start=1):
        if not any(r):
            continue
        where = f"{level} registry row {i}"
        if len(r) < 6:
            rep.add("TABLE-ROW", where, f"Row has {len(r)} columns, need at least 6: {r}")
            continue
        fid, src, st, tgt, tt, payload = r[0], r[1], r[2].upper(), r[3], r[4].upper(), r[5]
        if not re.fullmatch(r"DF-\d+", fid):
            rep.add("TABLE-ID", where, f"Flow ID `{fid}` is not of the form DF-XX.")
        if fid in seen:
            rep.add("TABLE-DUP-ID", where, f"`{fid}` appears more than once in the {level} registry.")
        seen.add(fid)
        bad_type = False
        for t in (st, tt):
            if t not in TYPES:
                rep.add("TABLE-TYPE", f"{fid}", f"Type `{t}` is not EE, P or DS.")
                bad_type = True
        if bad_type:
            continue
        for node, t in ((src, st), (tgt, tt)):
            if not re.fullmatch(ID_BY_TYPE[t], node):
                rep.add("TABLE-ID-PREFIX", fid, f"Node `{node}` is declared as {t} but its ID does not look like one.")
        flows.append(Flow(fid, src, st, tgt, tt, payload))
    return flows


def parse_attrs(text: str) -> Dict[str, bool]:
    """'a (String), b (Decimal, generated)' -> {'a': False, 'b': True}; value = derived/generated."""
    text = text.replace("`", "")
    items, depth, cur = [], 0, ""
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        if ch == "," and depth == 0:
            items.append(cur)
            cur = ""
        else:
            cur += ch
    items.append(cur)
    out: Dict[str, bool] = {}
    for it in items:
        it = it.strip()
        if not it:
            continue
        name = it.split("(")[0].strip().lower()
        mods = it[it.find("(") + 1:].lower() if "(" in it else ""
        if name:
            out[name] = any(w in mods for w in ("generated", "derived", "computed", "system-assigned"))
    return out


# --------------------------------------------------------------------------- #
# The validator
# --------------------------------------------------------------------------- #
def validate_text(md: str, urs: Optional[dict] = None) -> Report:
    rep = Report()
    md = md.replace("\r\n", "\n")

    # --- 0. structure ------------------------------------------------------ #
    sections = split_sections(md)
    for n, title in REQUIRED_SECTIONS.items():
        if not re.search(rf"^#{{1,3}}\s*{n}\.\s*{re.escape(title)}", md, re.I | re.M):
            rep.add("STRUCT-SECTION", f"Section {n}", f"Missing required section `{n}. {title}`.")
    leftovers = sorted(set(re.findall(r"\{\{[^}\n]+\}\}", md)))
    if leftovers:
        rep.add("STRUCT-PLACEHOLDER", "document", f"Unfilled placeholders: {', '.join(leftovers[:6])}")
    if not re.search(r"^project_name:", md, re.M):
        rep.add("STRUCT-FRONTMATTER", "front matter", "No `project_name:` found in the YAML front matter.")
    rep.assumptions = [re.sub(r"\s+", " ", l.strip())[:160] for l in md.splitlines() if "[ASSUMPTION]" in l]

    all_tables = parse_tables(md)
    by_marker = {t.marker: t for t in all_tables if t.marker}
    sec = lambda n: sections.get(n, "")  # noqa: E731
    tables = lambda n: parse_tables(sec(n))  # noqa: E731

    # --- 1. registries ----------------------------------------------------- #
    l0_tbl, l1_tbl = by_marker.get("L0_FLOWS"), by_marker.get("L1_FLOWS")
    if not l0_tbl or not l0_tbl.rows:
        rep.add("TABLE-MISSING", "Section 2.2", "Missing or empty `<!-- LINTER_TABLE:L0_FLOWS -->` table.")
    if not l1_tbl or not l1_tbl.rows:
        rep.add("TABLE-MISSING", "Section 3.2", "Missing or empty `<!-- LINTER_TABLE:L1_FLOWS -->` table.")
    l0 = parse_flows(l0_tbl, "Level 0", rep) if l0_tbl else []
    l1 = parse_flows(l1_tbl, "Level 1", rep) if l1_tbl else []

    # --- 2. mermaid -------------------------------------------------------- #
    blocks2, blocks3 = mermaid_blocks(sec(2)), mermaid_blocks(sec(3))
    if len(mermaid_blocks(md)) < 2 or not blocks2 or not blocks3:
        rep.add("MERMAID-COUNT", "Mermaid",
                f"Found {len(blocks2)} diagram(s) in Section 2 and {len(blocks3)} in Section 3; need at least one in each.")
    reported_nodes: Set[Tuple[str, str]] = set()
    diagram: Dict[str, Dict[str, Tuple[str, str, str]]] = {"Level 0": {}, "Level 1": {}}
    diagram_nodes: Dict[str, Dict[str, str]] = {"Level 0": {}, "Level 1": {}}
    for level, blocks in (("Level 0", blocks2), ("Level 1", blocks3)):
        for bi, block in enumerate(blocks, start=1):
            res = parse_mermaid(block)
            diagram_nodes[level].update(res.nodes)
            for code, line in res.issues:
                rep.add(code, f"{level} diagram {bi}", f"`{line}`")
            for s, t, label, raw in res.edges:
                if not label:
                    rep.add("MERMAID-UNLABELED", f"{level} diagram {bi}", f"Edge has no payload label: `{raw}`")
                    continue
                m = re.match(r"^\s*(DF-\d+)\s*:\s*(.+?)\s*$", label)
                if not m:
                    rep.add("MERMAID-DFID", f"{level} diagram {bi}", f'Edge label `{label}` is not "DF-XX: Payload Name".')
                    continue
                cs, ct = canon(res.nodes.get(s, "")), canon(res.nodes.get(t, ""))
                for mid, c in ((s, cs), (t, ct)):
                    if c is None and (level, mid) not in reported_nodes:
                        reported_nodes.add((level, mid))
                        rep.add("MERMAID-NODE-ID", f"{level} diagram {bi}",
                                f"Node `{mid}` has no quoted label starting with ACT-XX / Px.x / DS-XX.")
                if cs and ct:
                    diagram[level][m.group(1)] = (cs, ct, m.group(2).strip())

    for level, flows in (("Level 0", l0), ("Level 1", l1)):
        if not flows or not diagram[level]:
            continue
        reg = {f.id: (f.src, f.tgt, f.payload) for f in flows}
        for fid in sorted(set(reg) - set(diagram[level])):
            rep.add("MERMAID-DRIFT", f"{level}/{fid}", f"{fid} is in the registry ({reg[fid][0]} -> {reg[fid][1]}) but not drawn.")
        for fid in sorted(set(diagram[level]) - set(reg)):
            d = diagram[level][fid]
            rep.add("MERMAID-DRIFT", f"{level}/{fid}", f"{fid} is drawn ({d[0]} -> {d[1]}) but not in the registry.")
        for fid in sorted(set(reg) & set(diagram[level])):
            r, d = reg[fid], diagram[level][fid]
            if (r[0], r[1]) != (d[0], d[1]) or r[2].lower() != d[2].lower():
                rep.add("MERMAID-DRIFT", f"{level}/{fid}",
                        f"Registry says `{r[0]} -> {r[1]}: {r[2]}`, diagram says `{d[0]} -> {d[1]}: {d[2]}`.")

    if not l1:
        return _finish(rep, l0, l1)

    # --- 3. level rules & topology ---------------------------------------- #
    for f in l0:
        for node, t in ((f.src, f.src_type), (f.tgt, f.tgt_type)):
            if t == "P" and node != "P0":
                rep.add("L0-SINGLE-PROCESS", f.id, f"Level 0 contains process `{node}`; only `P0` is allowed.")
            if t == "DS":
                rep.add("L0-NO-STORE", f.id, f"Level 0 contains data store `{node}`.")

    in_deg: Dict[str, int] = defaultdict(int)
    out_deg: Dict[str, int] = defaultdict(int)
    processes: Set[str] = set()
    stores: Set[str] = set()
    actors_l1: Set[str] = set()
    for f in l1:
        if f.src_type == "P":
            processes.add(f.src)
            out_deg[f.src] += 1
        if f.tgt_type == "P":
            processes.add(f.tgt)
            in_deg[f.tgt] += 1
        for node, t in ((f.src, f.src_type), (f.tgt, f.tgt_type)):
            if t == "DS":
                stores.add(node)
            elif t == "EE":
                actors_l1.add(node)
        if (f.src_type, f.tgt_type) in {("EE", "EE"), ("DS", "DS"), ("EE", "DS"), ("DS", "EE")}:
            rep.add("TOPO-BYPASS", f.id, f"Direct flow `{f.src} ({f.src_type}) -> {f.tgt} ({f.tgt_type})` is forbidden.")
        for bad in FORBIDDEN_PAYLOAD_WORDS:
            if re.search(bad, f.payload.lower()):
                rep.add("NAMING-FLOW", f.id, f"Payload `{f.payload}` contains a verb/control word ({bad}).")
                break
        else:
            first = f.payload.split()[0].lower() if f.payload.split() else ""
            if first in LEADING_VERBS:
                rep.add("NAMING-FLOW-VERB", f.id, f"Payload `{f.payload}` starts with the verb `{first}`.")

    for p in sorted(processes):
        if not re.fullmatch(r"P[1-9]\d*\.0", p):
            rep.add("L1-PROCESS-ID", p, f"Level 1 process `{p}` is not numbered Px.0.")
        i, o = in_deg[p], out_deg[p]
        if i >= 1 and o == 0:
            rep.add("TOPO-BLACKHOLE", p, f"`{p}` has in-degree {i} but out-degree 0.")
        elif i == 0 and o >= 1:
            rep.add("TOPO-MIRACLE", p, f"`{p}` has in-degree 0 but out-degree {o}.")

    if len(processes) > 9:
        rep.add("TOPO-P-COUNT-HIGH", "Level 1",
                f"{len(processes)} processes ({', '.join(sorted(processes))}); maximum is 9.")
    elif len(processes) < 5:
        rep.add("TOPO-P-COUNT-LOW", "Level 1", f"Only {len(processes)} Level 1 process(es).")

    writes: Dict[str, List[Flow]] = defaultdict(list)  # DS -> P->DS flows
    reads: Dict[str, List[Flow]] = defaultdict(list)   # DS -> DS->P flows
    for f in l1:
        if f.src_type == "P" and f.tgt_type == "DS":
            writes[f.tgt].append(f)
        elif f.src_type == "DS" and f.tgt_type == "P":
            reads[f.src].append(f)

    # --- 4. balancing ------------------------------------------------------ #
    def ext(flows: List[Flow]) -> Set[Tuple[str, str, str, str]]:
        s = set()
        for f in flows:
            if f.src_type == "EE":
                s.add((f.id, "IN", f.src, f.payload.lower()))
            if f.tgt_type == "EE":
                s.add((f.id, "OUT", f.tgt, f.payload.lower()))
        return s

    if l0:
        e0, e1 = ext(l0), ext(l1)
        for k in sorted(e0 - e1):
            rep.add("BALANCE-MISSING", k[0], f"Level 0 {k[1]} flow `{k[3]}` with {k[2]} is not at Level 1 (same ID, entity and name).")
        for k in sorted(e1 - e0):
            rep.add("BALANCE-ORPHAN", k[0], f"Level 1 {k[1]} flow `{k[3]}` with {k[2]} is not declared at Level 0.")

    # --- 5. Section 1: entities -------------------------------------------- #
    ent_tbl = find_table(tables(1), "entity id")
    entities: Set[str] = set()
    if ent_tbl:
        i_id, i_in, i_out = ent_tbl.col("entity id"), ent_tbl.col("inbound"), ent_tbl.col("outbound")
        for r in ent_tbl.rows:
            eid = cell(r, i_id)
            if not eid:
                continue
            entities.add(eid)
            if l0:
                want_in = sorted(f.id for f in l0 if f.tgt == eid)
                want_out = sorted(f.id for f in l0 if f.src == eid)
                got_in, got_out = sorted(set(df_ids(cell(r, i_in)))), sorted(set(df_ids(cell(r, i_out))))
                if want_in != got_in or want_out != got_out:
                    rep.add("ENTITY-FLOWS-MISMATCH", eid,
                            f"Section 1 lists in={got_in} out={got_out}; Level 0 registry has in={want_in} out={want_out}.")
                if not want_in and not want_out:
                    rep.add("TOPO-EE-ORPHAN", eid, f"{eid} has no Level 0 flows.")
        for a in sorted(actors_l1 - entities):
            rep.add("ENTITY-UNDEFINED", a, f"`{a}` is used in flows but not defined in Section 1.")

    # --- 6. Section 3.3: process sufficiency ------------------------------- #
    proc_tbl = find_table(tables(3), "process id")
    proc_names: Dict[str, str] = {}
    if proc_tbl:
        i_id, i_nm = proc_tbl.col("process id"), proc_tbl.col("process name")
        i_in, i_out = proc_tbl.col("inbound"), proc_tbl.col("outbound")
        listed = set()
        for r in proc_tbl.rows:
            pid = cell(r, i_id)
            if not pid:
                continue
            listed.add(pid)
            proc_names[pid] = cell(r, i_nm)
            if pid in processes:
                want_in = sorted(f.id for f in l1 if f.tgt == pid)
                want_out = sorted(f.id for f in l1 if f.src == pid)
                got_in, got_out = sorted(set(df_ids(cell(r, i_in)))), sorted(set(df_ids(cell(r, i_out))))
                if want_in != got_in or want_out != got_out:
                    rep.add("PROC-TABLE-MISMATCH", pid,
                            f"3.3 lists in={got_in} out={got_out}; registry has in={want_in} out={want_out}.")
        for p in sorted(processes - listed):
            rep.add("PROC-TABLE-MISSING", p, f"`{p}` is in the registry but not in the 3.3 table.")
    else:
        rep.add("PROC-TABLE-MISSING", "Section 3.3", "No process sufficiency table found (header `Process ID`).")
    for pid, node_label in diagram_nodes["Level 1"].items():
        cid = canon(node_label)
        if cid and cid.startswith("P") and ":" in node_label:
            proc_names.setdefault(cid, node_label.split(":", 1)[1].strip())
    seen_names: Dict[str, str] = {}
    for pid, name in sorted(proc_names.items()):
        words = name.split()
        if not words:
            continue
        head = words[0].lower()
        if head in NOUNISH_PROCESS_HEADS or head.endswith(NOUN_SUFFIXES):
            rep.add("NAMING-PROCESS", pid, f"`{name}` starts with `{words[0]}`, which reads as a noun; use Active Verb + Object.")
        if name.lower() in seen_names:
            rep.add("NAMING-PROCESS", pid, f"`{name}` duplicates the name of {seen_names[name.lower()]}.")
        seen_names[name.lower()] = pid

    # --- 7. Section 4: dictionary ------------------------------------------ #
    dict_tbl = find_table(tables(4), "flow id")
    dictionary: Dict[str, dict] = {}
    if dict_tbl:
        i_id, i_nm = dict_tbl.col("flow id"), dict_tbl.col("payload")
        i_at, i_sl = dict_tbl.col("attribute"), dict_tbl.col("sensitivity")
        for r in dict_tbl.rows:
            fid = cell(r, i_id)
            if fid:
                dictionary[fid] = {"name": cell(r, i_nm), "attrs": parse_attrs(cell(r, i_at)),
                                   "raw_attrs": cell(r, i_at), "labels": labels_in(cell(r, i_sl))}
    all_flows = {f.id: f for f in l0 + l1}
    for fid, f in sorted(all_flows.items()):
        d = dictionary.get(fid)
        if not d:
            rep.add("DICT-MISSING", fid, f"`{fid}` ({f.payload}) has no row in Section 4.")
            continue
        if d["name"].lower() != f.payload.lower():
            rep.add("DICT-NAME-MISMATCH", fid, f"Registry `{f.payload}` vs dictionary `{d['name']}`.")
        if not d["labels"]:
            rep.add("DICT-LABEL", fid, "No valid sensitivity label ($Public/$Internal/$Confidential/$PII/$Credentials).")
        if not d["attrs"]:
            rep.add("DICT-ATTRS", fid, "No attributes listed.")
    for fid in sorted(set(dictionary) - set(all_flows)):
        rep.add("DICT-ORPHAN", fid, f"Dictionary row `{fid}` is not in any registry.")

    # --- 8. grey hole (heuristic) ------------------------------------------ #
    for p in sorted(processes):
        ins = [f for f in l1 if f.tgt == p]
        outs = [f for f in l1 if f.src == p]
        have: Set[str] = set()
        for f in ins:
            have |= set(dictionary.get(f.id, {}).get("attrs", {}))
        if not have:
            continue
        for f in outs:
            attrs = dictionary.get(f.id, {}).get("attrs", {})
            missing = sorted(a for a, derived in attrs.items() if not derived and a not in have)
            if missing:
                rep.add("GREY-HOLE", f"{p} -> {f.id}",
                        f"Output `{f.payload}` has attribute(s) {missing} not present in any input of `{p}`.")

    # --- 9. Section 5: stores ---------------------------------------------- #
    store_tbl = find_table(tables(5), "data store id")
    store_info: Dict[str, dict] = {}
    if store_tbl:
        i_id, i_nm = store_tbl.col("data store id"), store_tbl.col("store name")
        i_cr, i_sl, i_en = store_tbl.col("crud"), store_tbl.col("sensitivity"), store_tbl.col("encryption")
        for r in store_tbl.rows:
            sid = cell(r, i_id)
            if sid:
                store_info[sid] = {"name": cell(r, i_nm), "crud": cell(r, i_cr),
                                   "labels": labels_in(cell(r, i_sl)), "enc": cell(r, i_en)}
    for s in sorted(stores):
        if not reads[s] and not writes[s]:
            rep.add("TOPO-DS-ORPHAN", s, f"`{s}` has no flows.")
        info = store_info.get(s)
        if info is None:
            rep.add("STORE-MISSING", s, f"`{s}` is used in Level 1 but absent from Section 5.")
            continue
        sname = info["name"]
        if not info["labels"]:
            rep.add("DICT-LABEL", s, "Store has no valid sensitivity label.")
        if any(re.search(b, sname.lower()) for b in FORBIDDEN_PAYLOAD_WORDS):
            rep.add("NAMING-STORE", s, f"Store name `{sname}` contains a verb/control word.")
        is_audit = bool(re.search(r"audit|log|journal", sname, re.I))
        if reads[s] and not writes[s]:
            rep.add("TOPO-DS-NEVER-WRITTEN", s, f"`{s}` ({sname}) is read by {sorted({f.tgt for f in reads[s]})} but never written.")
        if writes[s] and not reads[s] and not is_audit:
            rep.add("TOPO-DS-NEVER-READ", s, f"`{s}` ({sname}) is written by {sorted({f.src for f in writes[s]})} but never read.")
        # CRUD <-> flows
        crud: Dict[str, Set[str]] = defaultdict(set)
        for pid, ops in re.findall(r"(P\d+\.\d+)\s*\(\s*([CRUD,\s/]+?)\s*\)", info["crud"]):
            crud[pid] |= set(re.findall(r"[CRUD]", ops))
        w_by = {f.src for f in writes[s]}
        r_by = {f.tgt for f in reads[s]}
        for pid, ops in sorted(crud.items()):
            if "R" in ops and pid not in r_by:
                rep.add("STORE-CRUD", s, f"CRUD says {pid} reads {s} but there is no {s} -> {pid} flow.")
            if ops & set("CUD") and pid not in w_by:
                rep.add("STORE-CRUD", s, f"CRUD says {pid} writes {s} but there is no {pid} -> {s} flow.")
        for pid in sorted(w_by):
            if not crud.get(pid, set()) & set("CUD"):
                rep.add("STORE-CRUD", s, f"Flow {pid} -> {s} exists but the CRUD matrix has no C/U/D for {pid}.")
        for pid in sorted(r_by):
            if "R" not in crud.get(pid, set()):
                rep.add("STORE-CRUD", s, f"Flow {s} -> {pid} exists but the CRUD matrix has no R for {pid}.")
        # xDECAF rule 1 + label propagation
        incoming: Set[str] = set()
        for f in writes[s]:
            incoming |= dictionary.get(f.id, {}).get("labels", set())
        lost = sorted((incoming & SENSITIVE) - info["labels"])
        if lost:
            rep.add("SEC-LABEL-PROPAGATION", s, f"`{s}` receives {['$' + l for l in lost]} but is labelled {sorted('$' + l for l in info['labels'])}.")
        if (info["labels"] | incoming) & {"PII", "Credentials"}:
            enc = info["enc"]
            positive = re.search(r"AES|encrypt|\bTDE\b|\bKMS\b|envelope", enc, re.I)
            negative = re.search(r"\bun-?encrypted\b|\bnot encrypted\b|\bno encryption\b|\$Unencrypted|^\s*none\b", enc, re.I)
            if not positive or negative:
                rep.add("SEC-RULE1", s, f"`{s}` holds $PII/$Credentials but its encryption cell is `{enc or '(empty)'}`.")

    for sid in sorted(set(store_info) - stores):
        rep.add("TOPO-DS-ORPHAN", sid, f"`{sid}` is defined in Section 5 but has no Level 1 flows.")

    # --- 10. security: credentials, STRIDE ---------------------------------- #
    for f in l1:
        d = dictionary.get(f.id)
        if d and "Credentials" in d["labels"] and f.tgt_type == "EE":
            blob = (f.payload + " " + d["raw_attrs"]).lower()
            if not re.search(r"token|hash|tokeni[sz]ed|session", blob):
                rep.add("SEC-RULE2", f.id, f"$Credentials flow to {f.tgt} ({f.payload}) does not look tokenized/hashed.")

    crossing = {f.id: f for f in l1 if not (f.src_type == "P" and f.tgt_type == "P")}
    for f in l0:
        crossing.setdefault(f.id, f)
    stride_tbl = find_table(tables(6), "boundary flow")
    if stride_tbl is None:
        for fid in sorted(crossing):
            rep.add("SEC-STRIDE-COVERAGE", fid, f"{fid} crosses a trust boundary but Section 6.2 has no STRIDE table.")
    else:
        i_fl, i_cat = stride_tbl.col("boundary flow"), stride_tbl.col("stride")
        i_mit = stride_tbl.col("mitigation")
        covered: Set[str] = set()
        for n, r in enumerate(stride_tbl.rows, start=1):
            ids = df_ids(cell(r, i_fl))
            if not ids:
                continue
            covered |= set(ids)
            cats = {STRIDE_TOKENS[t] for t in (x.upper() for x in re.split(r"[^A-Za-z]+", cell(r, i_cat))) if t in STRIDE_TOKENS}
            where = "/".join(ids)
            if not cats:
                rep.add("SEC-STRIDE-CATEGORY", where, f"STRIDE category cell `{cell(r, i_cat)}` names no S/T/R/I/D/E.")
            if not cell(r, i_mit).strip():
                rep.add("SEC-STRIDE-MITIGATION", where, "Mitigation cell is empty.")
            for fid in ids:
                f = all_flows.get(fid)
                if not f:
                    rep.add("SEC-STRIDE-UNKNOWN", fid, f"STRIDE row {n} cites `{fid}`, which is not in any registry.")
                    continue
                if cats and f.src_type == "EE" and "S" not in cats:
                    rep.add("SEC-STRIDE-EXPECTED", fid, "Entity -> process flow without Spoofing (S).")
                lab = dictionary.get(fid, {}).get("labels", set())
                if cats and lab & SENSITIVE and "I" not in cats:
                    rep.add("SEC-STRIDE-EXPECTED", fid, f"Sensitive payload {sorted('$' + l for l in lab & SENSITIVE)} without Information Disclosure (I).")
        for fid in sorted(set(crossing) - covered):
            f = crossing[fid]
            rep.add("SEC-STRIDE-COVERAGE", fid, f"{fid} `{f.payload}` ({f.src} -> {f.tgt}) crosses a trust boundary but has no STRIDE row.")
    if writes and not any(re.search(r"audit|log|journal|ledger", info["name"], re.I) for info in store_info.values()):
        rep.add("SEC-NO-AUDIT-STORE", "Section 5", "State-changing processes exist but no audit/log store is defined.")

    # --- 11. Section 7: traceability ---------------------------------------- #
    trace_tbl = find_table(tables(7), "user story")
    all_stores = set(store_info) | stores
    if not trace_tbl:
        rep.add("TRACE-MISSING", "Section 7", "No traceability table found (header `URS User Story ID`).")
    else:
        i_us, i_ep = trace_tbl.col("user story"), trace_tbl.col("epic")
        i_ac, i_pr = trace_tbl.col("actor"), trace_tbl.col("process")
        i_fl, i_ds = trace_tbl.col("flows", "data flow"), trace_tbl.col("stores", "data store")
        t_us: Set[str] = set()
        t_ep: Set[str] = set()
        t_pr: Set[str] = set()
        t_fl: Set[str] = set()
        t_ds: Set[str] = set()
        for r in trace_tbl.rows:
            us = cell(r, i_us)
            if not us:
                continue
            t_us.add(us)
            t_ep |= set(re.findall(r"EPIC-\d+", cell(r, i_ep)))
            prs, fls = re.findall(r"P\d+\.\d+", cell(r, i_pr)), df_ids(cell(r, i_fl))
            dss, acs = re.findall(r"DS-\d+", cell(r, i_ds)), re.findall(r"ACT-\d+", cell(r, i_ac))
            t_pr |= set(prs)
            t_fl |= set(fls)
            t_ds |= set(dss)
            for ref, pool, kind in ([(p, processes, "process") for p in prs] + [(x, set(all_flows), "flow") for x in fls]
                                    + [(d, all_stores, "data store") for d in dss] + [(a, entities | actors_l1, "actor") for a in acs]):
                if ref not in pool:
                    rep.add("TRACE-REF", us, f"{us} cites {kind} `{ref}` which does not exist.")
        for p in sorted(processes - t_pr):
            rep.add("TRACE-PROCESS-ORPHAN", p, f"`{p}` is not traced to any user story.")
        for fid in sorted(set(all_flows) - t_fl):
            rep.add("TRACE-FLOW-ORPHAN", fid, f"{fid} is not referenced in Section 7.")
        for d in sorted(all_stores - t_ds):
            rep.add("TRACE-STORE-ORPHAN", d, f"{d} is not referenced in Section 7.")
        if urs:
            urs_us = {s["id"] for s in urs.get("stories", [])}
            for us in sorted(urs_us - t_us):
                rep.add("TRACE-URS-UNCOVERED", us, f"URS story {us} is not in Section 7.")
            for us in sorted(t_us - urs_us):
                rep.add("TRACE-URS-UNKNOWN", us, f"Section 7 cites {us}, which is not in the URS.")
            l1_epics = set(re.findall(r"EPIC-\d+", " ".join(r[-1] for r in (l1_tbl.rows if l1_tbl else []))))
            for e in urs.get("epics", []):
                if e["id"] not in t_ep and e["id"] not in l1_epics:
                    rep.add("TRACE-EPIC-UNMAPPED", e["id"], f"URS epic {e['id']} is not mapped in Section 7 or the Level 1 registry.")

    return _finish(rep, l0, l1)


def _finish(rep: Report, l0: List[Flow], l1: List[Flow]) -> Report:
    procs = {f.src for f in l1 if f.src_type == "P"} | {f.tgt for f in l1 if f.tgt_type == "P"}
    stores = {f.src for f in l1 if f.src_type == "DS"} | {f.tgt for f in l1 if f.tgt_type == "DS"}
    crossing = {f.id for f in l1 if not (f.src_type == "P" and f.tgt_type == "P")}
    rep.stats = {"level0_flows": len(l0), "level1_flows": len(l1), "level1_processes": len(procs),
                 "data_stores": len(stores), "boundary_crossing_flows": len(crossing),
                 "assumptions": len(rep.assumptions)}
    order = {"ERROR": 0, "WARN": 1}
    rep.findings.sort(key=lambda f: (order[f.severity], f.code, f.where))
    return rep


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def load_urs(path: str) -> Optional[dict]:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from parse_urs_context import parse_urs_path  # local import: only needed with --urs
    return parse_urs_path(Path(path))


def rules_markdown() -> str:
    out = ["# Validator rule catalogue", "",
           "Generated by `python scripts/validate_dfd.py --list-rules --markdown`. "
           "ERROR blocks delivery; WARN is a judgement call (fix it, or keep it and say why).", "",
           "| Code | Severity | What it catches | Typical fix |", "| :--- | :--- | :--- | :--- |"]
    for code, (sev, what, fix) in RULES.items():
        out.append(f"| `{code}` | {sev} | {what} | {fix} |")
    return "\n".join(out) + "\n"


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Deterministic DFD linter")
    ap.add_argument("dfd", nargs="?", help="DFD specification (.md)")
    ap.add_argument("--urs", help="URS file or directory; enables story/epic coverage checks")
    ap.add_argument("--strict", action="store_true", help="treat warnings as failures")
    ap.add_argument("--ignore", nargs="*", default=[], metavar="CODE", help="suppress findings whose code starts with CODE")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--quiet", action="store_true", help="only print the verdict line")
    ap.add_argument("--list-rules", action="store_true", help="print the rule catalogue and exit")
    ap.add_argument("--markdown", action="store_true", help="with --list-rules: markdown output")
    a = ap.parse_args(argv)

    if a.list_rules:
        if a.markdown:
            print(rules_markdown(), end="")
        else:
            for code, (sev, what, _) in RULES.items():
                print(f"{code:<24}{sev:<6} {what}")
        return 0
    if not a.dfd:
        ap.print_usage(sys.stderr)
        return 2
    path = Path(a.dfd)
    if not path.exists():
        print(f"File not found: {path}", file=sys.stderr)
        return 2

    urs = None
    if a.urs:
        try:
            urs = load_urs(a.urs)
        except Exception as exc:  # noqa: BLE001
            print(f"Could not read URS {a.urs}: {exc}", file=sys.stderr)
            return 2
    rep = validate_text(path.read_text(encoding="utf-8"), urs)
    rep.drop(a.ignore)
    failed = bool(rep.errors) or (a.strict and bool(rep.warnings))

    if a.json:
        print(json.dumps({"status": "FAIL" if failed else "PASS", "stats": rep.stats,
                          "errors": [f.as_dict() for f in rep.errors],
                          "warnings": [f.as_dict() for f in rep.warnings],
                          "assumptions": rep.assumptions}, indent=2))
        return 1 if failed else 0

    if not a.quiet:
        for title, items in (("ERRORS", rep.errors), ("WARNINGS", rep.warnings)):
            if items:
                print(f"\n{title} ({len(items)})")
                for f in items:
                    print(f"  [{f.code}] {f.where}: {f.message}")
                    if f.fix:
                        print(f"      fix: {f.fix}")
        s = rep.stats
        print(f"\nChecked {s.get('level0_flows', 0)} L0 flows, {s.get('level1_flows', 0)} L1 flows, "
              f"{s.get('level1_processes', 0)} processes, {s.get('data_stores', 0)} stores, "
              f"{s.get('boundary_crossing_flows', 0)} boundary-crossing flows; "
              f"{s.get('assumptions', 0)} [ASSUMPTION] tags.")
    verdict = "FAIL" if failed else "PASS"
    print(f"{'❌' if failed else '✅'} DFD VALIDATION {verdict}: {len(rep.errors)} error(s), {len(rep.warnings)} warning(s).")
    if rep.errors and not a.quiet:
        print("Fix root causes first - one wrong flow often causes several findings - then re-run until 0 errors.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
