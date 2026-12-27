# URS Generator Skill (ISO/IEC/IEEE 29148 + EARS + QUS)

Automated agent skill to transform raw meeting notes, transcripts, or product ideas into measurable, evidence-grounded, and deterministically validated **User Requirement Specification (URS)** documents following industry standards.

## Installation

```bash
npx skills add sepsarip/agent-skills --skill urs-generator
```

## Prerequisites

- **Python 3.8+** (standard library only, no third-party `pip` packages required).
- **`pdftotext`** (optional, from `poppler-utils`) to scan `.pdf` input files directly.

## Key Features

- **Strict Problem-Domain Boundary**: Rejects technical solution leakage (SQL, REST API, JSON, internal architecture, framework names) that belongs in the SRS.
- **Triple-Standard Syntax**: Combines **ISO 29148**, **EARS** (*Easy Approach to Requirements Syntax*), and **QUS** (*Quality User Story*) + **BDD Gherkin**.
- **Evidential Grounding (`A0 -> A2`)**: Traces every requirement claim back to numbered source evidence (`E-001`, ...).
- **Deterministic Python Linter**: Validates User Story atomicity, bans ambiguous qualitative qualifiers (*fast, user-friendly, robust*), flags unreplaced template placeholders, and checks passive pronouns automatically.
- **Dual Output**: Generates clean Markdown (`.md`) for version control and a self-contained interactive HTML dashboard (`.html`) with summary dashboard, **provenance (`A2`/`A1`/`A0`) and `TBD` filters**, text search, collapsible requirements, evidence hover previews, and print-to-PDF styling.

## Skill Architecture

```text
skills/urs-generator/
├── SKILL.md                           # Agent workflow & rules
├── assets/
│   ├── urs-template.md                # 5-section ISO 29148 / EARS template
│   └── urs-template.html              # Self-contained interactive HTML viewer
├── references/
│   ├── iso-ears-qus-standards.md      # Syntax rules & acceptance criteria standards
│   ├── srs-boundary-rules.md          # Problem vs. solution-domain guardrails
│   └── worked-example.md              # Passing reference specification
└── scripts/
    ├── scan_context.py                # Source miner -> evidence.json
    ├── urs_lib.py                     # Shared parser & validation rules
    ├── validate_urs.py                # Deterministic URS linter CLI
    └── render_urs.py                  # Validation-gated Markdown-to-HTML renderer
```

## Workflow

1. **Pre-flight Check**: Verify `python3` 3.8+ (and `pdftotext` for `.pdf` inputs).
2. **Scan Sources**: Mine raw notes/docs into `output/evidence.json`.
3. **Clarify Gaps**: Ask targeted questions for missing actors, numbers, or conflicts (or mark `[TBD]` / `[A0]`).
4. **Load Standards**: Read ISO/EARS/QUS and SRS boundary references.
5. **Draft URS**: Author `output/URS-<project>.md` from `assets/urs-template.md`.
6. **Validate**: Run `validate_urs.py` until exit `0`.
7. **Render & Hand Over**: Compile `output/URS-<project>.html` and summarize counts, `[A0]`/`[TBD]` decisions, and any waivers.

## Bundled Scripts

### 1. `scan_context.py`
Extracts candidate actors, numeric metrics, vague terms, conflicts, and requirement sentences from `.md`, `.txt`, `.csv`, `.json`, `.yaml`, `.html`, `.docx`, `.pptx`, `.xlsx` (and `.pdf` via `pdftotext`).

```bash
python3 skills/urs-generator/scripts/scan_context.py input/ --json output/evidence.json
```

### 2. `validate_urs.py`
Validates a URS Markdown file against structure, QUS/EARS, SRS-leak, provenance, placeholder, and traceability rules.

```bash
python3 skills/urs-generator/scripts/validate_urs.py output/URS-project.md --evidence output/evidence.json --summary
```

**Options**: `--evidence FILE`, `--strict`, `--json`, `--summary`, `--rules`.

### 3. `render_urs.py`
Validates and renders a URS Markdown file into a self-contained offline HTML viewer.

```bash
python3 skills/urs-generator/scripts/render_urs.py output/URS-project.md output/URS-project.html --evidence output/evidence.json
```

## Usage Example

> *"Use the `urs-generator` skill to draft a URS document from these project notes."*
