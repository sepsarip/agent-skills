# Pitch Deck Generator Skill

Transform raw startup ideas, PRDs, or application repositories into high-density, investor-ready pitch decks (Marp Markdown + interactive HTML) grounded in **Sequoia Capital**, **Y Combinator (YC)**, and **DocSend** empirical benchmarks.

---

## 📦 Installation

```bash
npx skills add sepsarip/agent-skills --skill pitch-deck-generator
```

## 📋 Prerequisites

* **Runtime**: Python 3.8+ (standard library only — zero `pip` dependencies).
* **Optional (PDF/PPTX Export)**: Node.js with `@marp-team/marp-cli` (see `references/export.md`).

---

## 📌 Overview

Founders and developers often struggle to translate technical products or raw ideas into compelling venture capital narratives—falling into traps like text walls, top-down market hallucinations (*"1% of a $50B market"*), or generic *"Proprietary AI"* moat claims.

The `pitch-deck-generator` skill enforces a disciplined, evidence-backed storytelling workflow. Every metric, market calculation, and claim carries an explicit provenance tag (`[VERIFIED: source]`, `[SOURCED: name year]`, `[BOTTOMS-UP]`, or `[ASSUMPTION]`), producing both a **Marp-compatible Markdown deck** (`deck.md`) and a **self-contained interactive HTML slide deck** (`deck.html`) with audit and investor-safe share modes.

---

## 🚀 Key Features

* **Adaptive Intake (Guided vs. Direct):** Interviews founders using plain-language questions (*The Bar Test*, English and Indonesian) or directly ingests PRDs, notes, or repositories.
* **VC Red-Flag Guardrails & Profiles:** Supports `standard` (10–12 slides), `pre-revenue`, `teaser` (5–8), `demo-day` (6–9), or custom profile JSONs, checking word density (≤45 visual words/slide), action titles, bottoms-up TAM, and banned red flags.
* **Provenance & Two-Stage Rendering:**
  * **Audit Mode (`--mode audit`):** Shows provenance badges and speaker notes for founder review and confirmation.
  * **Share Mode (`--mode share`):** Strips provenance badges, speaker notes, and scaffolding, converts `[SOURCED]` citations to footnotes, and refuses to render while any `[ASSUMPTION]` or validation error remains.
* **Bilingual Support (`en` / `id`):** Supports English and Indonesian slide labels, Rupiah formatting, and localized speaker notes.
* **Custom Branding:** Supports `--theme dark|light|auto`, `--accent "#rrggbb"`, `--font`, and `--logo`.

---

## 📂 Skill Architecture

```text
skills/pitch-deck-generator/
├── SKILL.md                          # Agent instructions, workflow & validation gate
├── assets/
│   ├── deck-template.md              # Marp Markdown structural template
│   ├── deck-template.html            # Interactive HTML presentation shell
│   ├── example-deck.en.md            # Complete passing English example deck
│   ├── example-deck.id.md            # Complete passing Indonesian example deck
│   └── profiles.json                 # Slide count & density profiles
├── references/
│   ├── vc-benchmarks.md              # Sequoia, YC & DocSend rules and action titles
│   ├── provenance.md                 # Tagging rules & evidence classification
│   ├── interview.md                  # Atomic discovery questions (en / id)
│   ├── slide-variants.md             # Pre-revenue, B2C, deep tech & merged slides
│   ├── export.md                     # PDF/PPTX export via Marp CLI
│   ├── validator-codes.md            # Validator error/warning code catalogue
│   └── changelog.md                  # Skill version history
└── scripts/
    ├── scan_context.py               # Workspace/PRD/repo signal scanner
    ├── validate_deck.py              # Profile, provenance, arithmetic & red-flag linter
    ├── render_deck.py                # Audit/share HTML & Marp Markdown renderer
    ├── deckkit.py                    # Shared Markdown/slide parser
    └── langdata.py                   # Language-specific patterns (en / id)
```

---

## 🏷️ Provenance & Evidence Rules

| Tag | Meaning | Required Evidence |
|---|---|---|
| `[VERIFIED: source]` | Stated by founder or found in a file | Source name, e.g. `founder brief`, `README.md`, `Stripe export, Oct 2026` |
| `[SOURCED: name year]` | Published by a third party | Publisher name + year or URL |
| `[BOTTOMS-UP]` | Computed from visible unit math | Explicit formula shown on the slide (`Customers × ACV`) |
| `[ASSUMPTION]` | Unconfirmed estimate | Must be confirmed, replaced, or removed before `--mode share` |

> Legacy `[FOUNDER-INPUT]` tags are read as `[ASSUMPTION]` with a warning.

---

## 📊 Slide & Visual Conventions

* **Action Titles:** Every slide heading (`## Label: Action title`) states a conclusion, never a passive label (`## Problem`).
* **Skim Test:** Visual body text stays ≤45 words per slide (profile-dependent); detail moves into speaker notes.
* **1:1 Problem-Solution Mirroring:** Pain points on the Problem slide map one-to-one to outcomes on the Solution slide.
* **Product Workflow:** Uses a ` ```flow ` code block (`Input -> Engine -> Output`, 3–4 steps), not Mermaid.
* **Speaker Notes:** Every slide includes a plain HTML comment (`<!-- 50-80 spoken words -->`, 20–30 seconds).

---

## 🛠️ Bundled Scripts

### 1. `scan_context.py`
Scans a target project directory or documentation folder for READMEs, manifests, docs, and product signals.

```bash
python3 skills/pitch-deck-generator/scripts/scan_context.py /path/to/project --output /tmp/pitch_context.json
```

### 2. `validate_deck.py`
Validates slide structure, provenance tags, unit math, visual word limits, speaker notes, and VC red flags.

```bash
python3 skills/pitch-deck-generator/scripts/validate_deck.py deck.md --outline --checklist
```

**Options:**
* `--profile PROFILE`: `standard`, `pre-revenue`, `teaser`, `demo-day`, or path to custom JSON.
* `--mode {draft,share}`: `share` fails on any remaining `[ASSUMPTION]`.
* `--lang {auto,en,id}`: Override language detection.
* `--outline` / `--checklist`: Print headline story read-through or open `[ASSUMPTION]` checklist.
* `--ignore CODES`: Comma-separated issue codes to suppress.
* `--strict` / `--json`: Fail on warnings / emit JSON output.

### 3. `render_deck.py`
Compiles `deck.md` into an interactive HTML deck or cleaned Marp Markdown.

```bash
# Founder review (shows provenance badges & speaker notes)
python3 skills/pitch-deck-generator/scripts/render_deck.py deck.md --output deck.audit.html --mode audit --export-notes script.md

# Investor share render (validated, strips badges & notes)
python3 skills/pitch-deck-generator/scripts/render_deck.py deck.md --output deck.html --mode share
```

**Options:**
* `--format {html,marp}`: Output interactive HTML or cleaned Marp Markdown (for PDF/PPTX export).
* `--mode {audit,share}`: Audit review vs. investor-safe share render.
* `--theme {dark,light,auto}`, `--accent "#rrggbb"`, `--font "..."`, `--logo path`: Custom branding.

---

## 💬 Usage Example

> *"Turn this PRD/repo into a 10-12 slide investor pitch deck in Markdown and HTML."*
