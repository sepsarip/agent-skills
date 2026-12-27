#!/usr/bin/env python3
"""validate_urs.py - deterministic URS linter (ISO/IEC/IEEE 29148 + EARS + QUS).

Usage:
  python validate_urs.py URS.md [--evidence evidence.json] [--strict] [--json] [--summary]

Exit codes: 0 pass | 1 violations (errors, or warnings under --strict) | 2 usage / file problem
Rules live in urs_lib.py; run with --rules to list them.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import urs_lib  # noqa: E402

RULES = {
    "STRUCT": "5 mandatory sections present, numbered, in order",
    "SRS-LEAK / SRS-SOFT": "no solution-domain terms (databases, APIs, frameworks); soft list only warns",
    "AMBIGUOUS": "no vague qualifiers (fast, user-friendly, secure, etc.) - numbers or [TBD] instead",
    "QUS-WELLFORMED": "story parses as As a / I want to / so that (English or Indonesian)",
    "NON-USER-ROLE / GENERIC-ROLE": "actor is a named human role or external business system",
    "ACTOR-UNDECLARED": "every story actor appears in Section 2",
    "QUS-ATOMICITY / QUS-LIST": "one action per story (no 'and', 'as well as', '&', 'serta', 'dan')",
    "EARS / NORMATIVE": "EARS statement present, valid pattern, SHALL/SHOULD/MAY (WILL alone is not a requirement)",
    "PROVENANCE / SOURCE / TBD-PROV": "A0/A1/A2 tag; A2 needs Source, A1 needs Rationale, [TBD] implies A0",
    "AC-COUNT / AC-CATEGORY / AC-GHERKIN / AC-ID": "3-7 unique ACs, Happy+Negative+Boundary/State tagged, Given/When/Then",
    "NUMBER-GROUNDING (warn)": "numbers in A0/A1 stories without [TBD] look invented",
    "PRONOUN / PASSIVE (warn)": "no vague pronouns or agent-less passive voice in EARS and ACs",
    "RTM / DUP-ID": "every story listed in Section 5, no unknown or duplicate IDs",
}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path", nargs="?")
    ap.add_argument("--evidence", help="evidence JSON produced by scan_context.py --json")
    ap.add_argument("--strict", action="store_true", help="treat warnings as errors")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--summary", action="store_true", help="append hand-over summary (A0/TBD items, counts)")
    ap.add_argument("--rules", action="store_true", help="list the rules and exit")
    a = ap.parse_args()

    if a.rules:
        for k, v in RULES.items():
            print(f"{k:34} {v}")
        return 0
    if not a.path:
        ap.print_usage(sys.stderr)
        return 2
    p = Path(a.path)
    if not p.is_file():
        print(f"File not found: {p}", file=sys.stderr)
        return 2

    evidence_ids = None
    if a.evidence:
        try:
            data = json.loads(Path(a.evidence).read_text(encoding="utf-8"))
            evidence_ids = {e["id"] for e in data.get("evidence", [])}
        except (OSError, ValueError, KeyError) as exc:
            print(f"Cannot read evidence file: {exc}", file=sys.stderr)
            return 2

    doc = urs_lib.parse_doc(p.read_text(encoding="utf-8", errors="replace"))
    issues = urs_lib.lint(doc, evidence_ids)
    summary = urs_lib.summarize(doc, issues)
    errors = [i for i in issues if i.severity == "error"]
    warns = [i for i in issues if i.severity == "warn"]
    failed = bool(errors) or (a.strict and bool(warns))

    if a.json:
        print(json.dumps({"passed": not failed, "issues": [i.to_dict() for i in issues], "summary": summary},
                         indent=2, ensure_ascii=False))
        return 1 if failed else 0

    if failed:
        print(f"URS VALIDATION FAILED - {len(errors)} error(s), {len(warns)} warning(s)"
              f"{' (strict: warnings count)' if a.strict else ''}")
    else:
        print(f"URS VALIDATION PASSED - 0 errors, {len(warns)} warning(s)")
    for i in errors:
        print("  " + str(i))
    for i in warns:
        print("  " + str(i))
    for w in summary["waivers"]:
        print(f"  WAIVED line {w['line']}: {','.join(w['codes'])} -- {w['reason']}")

    if a.summary:
        pr = summary["provenance"]
        print(f"\nSUMMARY  {summary['user_stories']} user stories, {summary['nfrs']} NFRs, "
              f"{summary['acceptance_criteria']} ACs | A2={pr['A2']} A1={pr['A1']} A0={pr['A0']}")
        if summary["open_items"]:
            print("DECISIONS NEEDED (A0 / [TBD]):")
            for o in summary["open_items"]:
                print(f"  - {o['id']} {o['title']}  [{o['level']}{', TBD' if o['tbd'] else ''}]")
        else:
            print("DECISIONS NEEDED: none")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
