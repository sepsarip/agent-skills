#!/usr/bin/env python3
"""scan_context.py - mine source material for actors, numbers, vague words and
candidate requirements, and record every hit as numbered evidence (E-001...).

The evidence IDs are what let a URS story say `Source: E-004` and let
validate_urs.py --evidence verify the citation exists. That is the
deterministic defence against invented requirements.

Usage:
  python scan_context.py <file_or_dir> [--json evidence.json] [--limit 25]

Reads: .md .txt .csv .tsv .json .yaml .html .rst  and  .docx .pptx .xlsx (stdlib only)
       .pdf via the `pdftotext` command if installed (otherwise reported as skipped)
"""
import argparse
import html
import json
import re
import shutil
import subprocess
import sys
import zipfile
from collections import defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
from urs_lib import VAGUE_RE  # noqa: E402  (keeps scan and validator vocabulary identical)

SKIP_DIRS = {".git", "node_modules", "__pycache__", "output", "outputs", ".venv", "venv", "urs-generator"}
TEXT_EXT = {".md", ".txt", ".csv", ".tsv", ".json", ".yaml", ".yml", ".html", ".htm", ".rst"}
OFFICE_EXT = {".docx", ".pptx", ".xlsx"}
MAX_BYTES = 8_000_000
MAX_UNCOMPRESSED_BYTES = MAX_BYTES * 4
SECRET_RE = re.compile(
    r"(?i)((?:password|passwd|secret|api[_-]?key|access[_-]?token|private[_-]?key)\s*[:=]\s*)\S+"
    r"|(\bBearer\s+)[A-Za-z0-9._\-]+"
    r"|(\bsk-)[A-Za-z0-9]{16,}"
)


def _redact_secrets(text: str) -> str:
    def _sub(m: re.Match) -> str:
        prefix = m.group(1) or m.group(2) or m.group(3) or ""
        return f"{prefix}[REDACTED]"
    return SECRET_RE.sub(_sub, text)

ACTOR_WORDS = (
    r"admin(?:istrator)?|manager|buyer|seller|operator|client|auditor|staff|cashier|clerk|member|"
    r"guest|customer|supplier|vendor|approver|reviewer|supervisor|technician|driver|courier|owner|"
    r"director|teacher|student|patient|doctor|nurse|"
    r"pengguna|pelanggan|pembeli|penjual|kasir|manajer|petugas|staf|karyawan|pemilik|pemasok|"
    r"kurir|pengawas|direktur|guru|siswa|pasien|dokter|perawat"
)
GENERIC_ACTORS = {"user", "pengguna"}
ACTOR_RE = re.compile(rf"(?<!\w)(user|{ACTOR_WORDS})s?(?!\w)", re.I)
ROLE_PHRASE_RE = re.compile(r"\b(?:as an?|sebagai(?: seorang)?)\s+([A-Za-z][\w ]{2,40}?)\s*[,:]", re.I)

UNITS = (r"ms|milliseconds?|seconds?|secs?|minutes?|mins?|hours?|hrs?|days?|weeks?|months?|years?|"
         r"mb|gb|kb|tb|mbps|rps|tps|users?|requests?|transactions?|records?|rows?|attempts?|"
         r"characters?|detik|menit|jam|hari|minggu|bulan|tahun|pengguna|transaksi|kali|karakter|orang")
NUM = r"(?:\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d+)?)"
# `%` is not a word character, so it must not be followed by \b (the bug in the first version)
METRIC_RE = re.compile(rf"(?<![\w.]){NUM}\s*(?:%|(?:{UNITS})(?!\w))", re.I)
CURRENCY_RE = re.compile(r"(?:\bRp\.?|\bIDR|\bUSD|\$)\s*\d[\d.,]*(?:\s*(?:ribu|juta|miliar|k|m|bn)(?!\w))?", re.I)
REQ_RE = re.compile(r"(?<!\w)(must|shall|should|need to|needs to|has to|have to|required|want to|wants to|"
                    r"harus|wajib|perlu|ingin|diharapkan)(?!\w)", re.I)


# ----------------------------------------------------------------- readers
def _parse_xml_bytes(raw: bytes) -> ET.Element:
    try:
        return ET.fromstring(raw)
    except ET.ParseError:
        cleaned = re.sub(rb"<(/?)[A-Za-z0-9_]+:", rb"<\1", raw)
        cleaned = re.sub(rb"\s+[A-Za-z0-9_]+:([A-Za-z0-9_]+=)", rb" \1", cleaned)
        return ET.fromstring(cleaned)


def _read_zip_xml(z: zipfile.ZipFile, name: str) -> ET.Element:
    info = z.getinfo(name)
    if info.file_size > MAX_UNCOMPRESSED_BYTES:
        raise ValueError(f"Uncompressed entry {name} exceeds {MAX_UNCOMPRESSED_BYTES} bytes")
    return _parse_xml_bytes(z.read(info))


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _para_text(elem: ET.Element) -> str:
    parts = []
    for node in elem.iter():
        t = _local(node.tag)
        if t == "t" and node.text:
            parts.append(node.text)
        elif t in ("tab", "br", "cr"):
            parts.append(" ")
    return html.unescape("".join(parts))


def read_docx(path: Path):
    with zipfile.ZipFile(path) as z:
        root = _read_zip_xml(z, "word/document.xml")
    paras = [_para_text(e) for e in root.iter() if _local(e.tag) == "p"]
    return [(i + 1, t) for i, t in enumerate(paras) if t.strip()]


def read_pptx(path: Path):
    out = []
    with zipfile.ZipFile(path) as z:
        names = sorted((n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)),
                       key=lambda n: int(re.findall(r"\d+", n)[0]))
        for n in names:
            slide_no = int(re.findall(r"\d+", n)[0])
            root = _read_zip_xml(z, n)
            for e in root.iter():
                if _local(e.tag) == "p":
                    t = _para_text(e)
                    if t.strip():
                        out.append((slide_no, t))   # "line" = slide number
    return out


def read_xlsx(path: Path):
    out = []
    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            sx = _read_zip_xml(z, "xl/sharedStrings.xml")
            shared = [
                html.unescape("".join(t.text or "" for t in si.iter() if _local(t.tag) == "t"))
                for si in sx.iter()
                if _local(si.tag) == "si"
            ]
        for name in sorted(n for n in z.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n)):
            sheet = _read_zip_xml(z, name)
            for row in sheet.iter():
                if _local(row.tag) != "row":
                    continue
                row_no = int(row.attrib.get("r", "0") or 0)
                cells = []
                for cell in row:
                    if _local(cell.tag) != "c":
                        continue
                    ctype = cell.attrib.get("t", "")
                    val = None
                    if ctype == "inlineStr":
                        val = "".join(t.text or "" for t in cell.iter() if _local(t.tag) == "t")
                    else:
                        v_el = next((ch for ch in cell if _local(ch.tag) == "v"), None)
                        if v_el is not None and v_el.text is not None:
                            if ctype == "s" and v_el.text.isdigit() and int(v_el.text) < len(shared):
                                val = shared[int(v_el.text)]
                            else:
                                val = v_el.text
                    if val is not None and val != "":
                        cells.append(html.unescape(val))
                if cells:
                    out.append((row_no, " | ".join(cells)))
    return out


def read_pdf(path: Path):
    exe = shutil.which("pdftotext")
    if not exe:
        return None
    res = subprocess.run([exe, "-layout", str(path), "-"], capture_output=True, text=True, timeout=120)
    if res.returncode != 0:
        print(f"  [skip] {path.name}: pdftotext exited {res.returncode}", file=sys.stderr)
        return None
    return [(i + 1, t) for i, t in enumerate(res.stdout.splitlines()) if t.strip()]


def read_any(path: Path):
    """Return [(line_no, text)] or None when the file cannot be read."""
    ext = path.suffix.lower()
    try:
        if ext in TEXT_EXT:
            raw = path.read_text(encoding="utf-8", errors="ignore")
            if ext in {".html", ".htm"}:
                raw = html.unescape(re.sub(r"<[^>]+>", " ", raw))
            return [(i + 1, t) for i, t in enumerate(raw.splitlines()) if t.strip()]
        if ext == ".docx":
            return read_docx(path)
        if ext == ".pptx":
            return read_pptx(path)
        if ext == ".xlsx":
            return read_xlsx(path)
        if ext == ".pdf":
            return read_pdf(path)
    except (OSError, zipfile.BadZipFile, KeyError, ValueError, ET.ParseError, subprocess.SubprocessError) as exc:
        print(f"  [skip] {path.name}: {exc}", file=sys.stderr)
    return None


def collect_files(target: Path):
    if target.is_file():
        return [target]
    files = []
    for p in sorted(target.rglob("*")):
        if not p.is_file():
            continue
        rel_dirs = p.relative_to(target).parts[:-1]
        if any(part in SKIP_DIRS or part.startswith(".") for part in rel_dirs):
            continue
        if p.name.upper().startswith("URS-") or p.name.lower().endswith("evidence.json") or p.stat().st_size > MAX_BYTES:
            continue                      # never re-scan our own output, never choke on huge files
        if p.suffix.lower() in TEXT_EXT | OFFICE_EXT | {".pdf"}:
            files.append(p)
    return files


# ----------------------------------------------------------------- scanning
def scan(target: Path):
    evidence, skipped = [], []
    counter = 0

    def add(kind, file, line, text, terms):
        nonlocal counter
        counter += 1
        redacted = _redact_secrets(re.sub(r"\s+", " ", text).strip())[:240]
        evidence.append({"id": f"E-{counter:03d}", "kind": kind, "file": file, "line": line,
                         "text": redacted, "terms": terms})

    base = target if target.is_dir() else target.parent
    for f in collect_files(target):
        rel = str(f.relative_to(base)) if f != target else f.name
        rows = read_any(f)
        if rows is None:
            skipped.append(rel + (" (install poppler-utils for pdftotext, or paste the text into a .md file)"
                                  if f.suffix.lower() == ".pdf" else ""))
            continue
        for ln, text in rows:
            actors = sorted({m.group(1).lower() for m in ACTOR_RE.finditer(text)}
                            | {re.sub(r"\s+", " ", m.group(1)).lower() for m in ROLE_PHRASE_RE.finditer(text)})
            if actors:
                add("actor", rel, ln, text, actors)
            metrics = [m.group(0).strip() for m in METRIC_RE.finditer(text)] + \
                      [m.group(0).strip() for m in CURRENCY_RE.finditer(text)]
            if metrics:
                add("metric", rel, ln, text, metrics)
            vague = sorted({m.group(0).lower() for m in VAGUE_RE.finditer(text)})
            if vague:
                add("vague", rel, ln, text, vague)
            if REQ_RE.search(text):
                add("requirement", rel, ln, text, sorted({m.group(1).lower() for m in REQ_RE.finditer(text)}))
    return evidence, skipped


def find_conflicts(evidence):
    """Same unit, different values across the sources -> worth asking about (heuristic)."""
    by_unit = defaultdict(lambda: defaultdict(list))
    for e in evidence:
        if e["kind"] != "metric":
            continue
        for term in e["terms"]:
            m = re.match(rf"({NUM})\s*(%|[A-Za-z]+)", term)
            if m:
                by_unit[m.group(2).lower().rstrip("s")][m.group(1)].append(e["id"])
    return [{"unit": u, "values": {v: ids for v, ids in vals.items()}}
            for u, vals in by_unit.items() if len(vals) > 1 and u in {"%", "second", "sec", "minute", "hour", "day", "ms", "detik", "menit", "jam", "hari"}]


def report(evidence, skipped, limit):
    by_kind = defaultdict(list)
    for e in evidence:
        by_kind[e["kind"]].append(e)
    print(f"=== CONTEXT SCAN: {len(evidence)} evidence items ===")

    counts = defaultdict(int)
    for e in by_kind["actor"]:
        for t in e["terms"]:
            counts[t] += 1
    print("\nCANDIDATE ACTORS (human roles or external systems only):")
    if counts:
        for t, c in sorted(counts.items(), key=lambda x: -x[1])[:15]:
            tag = "  <- too generic, ask which role" if t in GENERIC_ACTORS else ""
            print(f"  - {t} (x{c}){tag}")
    else:
        print("  none found - ask the user who operates the product")

    print("\nNUMERIC EVIDENCE (usable for [A2] with `Source: E-###`):")
    if by_kind["metric"]:
        for e in by_kind["metric"][:limit]:
            print(f"  {e['id']} {e['file']}:{e['line']}  {', '.join(e['terms'])}  | {e['text'][:90]}")
    else:
        print("  NONE - every number in the URS must be [TBD] + [A0] unless the user supplies it")

    if by_kind["vague"]:
        print("\nVAGUE WORDS TO RESOLVE WITH NUMBERS (ask, or mark [TBD] + [A0]):")
        for e in by_kind["vague"][:limit]:
            print(f"  {e['id']} {e['file']}:{e['line']}  {', '.join(e['terms'])}  | {e['text'][:90]}")

    conflicts = find_conflicts(evidence)
    if conflicts:
        print("\nPOSSIBLE CONFLICTS (same unit, different values; verify before drafting):")
        for c in conflicts:
            print(f"  - {c['unit']}: " + "; ".join(f"{v} ({', '.join(ids)})" for v, ids in c["values"].items()))

    print(f"\nCANDIDATE REQUIREMENT STATEMENTS: {len(by_kind['requirement'])}")
    for e in by_kind["requirement"][:limit]:
        print(f"  {e['id']} {e['file']}:{e['line']}  | {e['text'][:110]}")
    if skipped:
        print("\nSKIPPED (could not read): " + "; ".join(skipped))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path")
    ap.add_argument("--json", help="write evidence JSON here (feed it to validate_urs.py --evidence)")
    ap.add_argument("--limit", type=int, default=25, help="max rows printed per section")
    a = ap.parse_args()
    target = Path(a.path)
    if not target.exists():
        print(f"Path not found: {target}", file=sys.stderr)
        return 2
    evidence, skipped = scan(target)
    report(evidence, skipped, a.limit)
    if a.json:
        Path(a.json).parent.mkdir(parents=True, exist_ok=True)
        Path(a.json).write_text(json.dumps({"evidence": evidence, "conflicts": find_conflicts(evidence),
                                            "skipped": skipped}, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"\nEvidence written to {a.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
