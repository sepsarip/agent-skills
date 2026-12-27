"""Shared Markdown, table, frontmatter, and Mermaid helpers for dataflow-generator (stdlib only)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

_OPEN = r"(?:\(\(|\[\(|\[\[|\(\[|\[|\(|\{)"
_CLOSE = r"(?:\)\)|\)\]|\]\]|\]\)|\]|\)|\})"
NODE_RE = re.compile(r"(?<![\w.-])([A-Za-z_]\w*)\s*" + _OPEN + r'\s*"([^"]*)"\s*' + _CLOSE)
EDGE_A = re.compile(r'^\s*([A-Za-z_]\w*)\s*(?:-->|==>|-\.->)\s*(?:\|\s*"?(.*?)"?\s*\|)?\s*([A-Za-z_]\w*)\s*;?\s*$')
EDGE_B = re.compile(r'^\s*([A-Za-z_]\w*)\s*(?:--|==)\s*"?([^"]*?)"?\s*(?:-->|==>)\s*([A-Za-z_]\w*)\s*;?\s*$')
SKIP_LINE = re.compile(r"^\s*(?:flowchart|graph|subgraph|end|classDef|class|style|linkStyle|direction|click)\b|^\s*%%", re.I)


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


@dataclass
class MermaidResult:
    nodes: Dict[str, str] = field(default_factory=dict)  # mermaid id -> label
    edges: List[Tuple[str, str, Optional[str], str]] = field(default_factory=list)  # src, tgt, label, raw
    issues: List[Tuple[str, str]] = field(default_factory=list)  # (code, raw line)


def front_matter(md: str) -> Dict[str, str]:
    """Parse flat key: value YAML frontmatter block."""
    m = re.match(r"^---\n(.*?)\n---\n", md.replace("\r\n", "\n"), re.S)
    out: Dict[str, str] = {}
    if m:
        for line in m.group(1).splitlines():
            k, _, v = line.partition(":")
            if k.strip() and v.strip():
                out[k.strip()] = v.strip().strip('"')
    return out


def strip_comments_and_fences(md: str, keep_mermaid: bool = False) -> str:
    """Remove HTML comments and fenced code blocks (optionally keeping mermaid blocks)."""
    text = re.sub(r"<!--.*?-->", "", md, flags=re.S)
    out: List[str] = []
    in_fence = False
    is_mermaid = False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("```"):
            if not in_fence:
                in_fence = True
                is_mermaid = s[3:].strip().lower() == "mermaid"
                if keep_mermaid and is_mermaid:
                    out.append(line)
            else:
                if keep_mermaid and is_mermaid:
                    out.append(line)
                in_fence = False
                is_mermaid = False
            continue
        if not in_fence or (keep_mermaid and is_mermaid):
            out.append(line)
    return "\n".join(out)


def split_raw(line: str) -> List[str]:
    """Split a Markdown table row preserving escaped pipes and inline formatting."""
    inner = line.strip()
    if inner.startswith("|"):
        inner = inner[1:]
    if inner.endswith("|") and not inner.endswith(r"\|"):
        inner = inner[:-1]
    return [c.replace("\\|", "|").strip() for c in re.split(r"(?<!\\)\|", inner)]


def split_cells(line: str) -> List[str]:
    """Split a Markdown table row preserving escaped pipes and stripping backticks/asterisks."""
    return [c.strip("`*").strip() for c in split_raw(line)]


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
                marker = None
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
