# Changelog

## 0.2.1

Security and provenance hygiene fixes:
- `assets/deck-template.md`: Replaced pre-baked `[VERIFIED: {{SOURCE}}]` tags on unfilled placeholders with neutral provenance placeholders defaulting unconfirmed claims to `[ASSUMPTION]`.
- `SKILL.md`: Scoped `scan_context.py` explicitly to the founder's own project directory and added an **Untrusted Workspace Content Boundary** rule.
- `scripts/scan_context.py`: Added `_untrusted_data_notice` inert-data boundary metadata to JSON output.
- `references/export.md`: Pinned `@marp-team/marp-cli@4` instead of `@latest` and documented workspace containment for `--allow-local-files`.

## 0.2.0

A rewrite driven by a review of 0.1.0. Short version: fix what broke, enforce what was only written down, and stop
shipping guesses.

### Bugs fixed

- **Mermaid in hidden slides** rendered empty or clipped. Diagrams are now pure CSS from a `flow` block; there is no
  CDN, no Mermaid, and the same block degrades to a bold arrow chain in Marp exports.
- **PDF export** printed light text on white (no `print-color-adjust`, no `@page`). The HTML deck now prints one 1280x720
  page per slide with backgrounds forced on (verified in Chromium: 12 slides, 12 pages).
- **XSS path in the overview grid** (`innerHTML` with decoded heading text). Grid cards use `textContent`; all slide text
  is escaped; links allow only `http(s)` and `mailto`; a CSP pins the single inline script by hash.
- **Template substitution** re-scanned already-substituted text for `{{...}}`. Substitution is now a single pass.
- **Non-notes HTML comments** (`<!-- _class: ... -->`) printed on the slide. Marp directives are now recognised and
  consumed; every other comment is a speaker note.
- **Keyboard shortcuts** fired on Ctrl/Cmd+S and Cmd+G. Modifier keys are ignored. Added Esc, Home/End, deep links
  (`#5`), swipe, fullscreen, theme switch.
- **Tall slides clipped** at the top (centering plus scrolling). The deck is a fixed 16:9 canvas scaled to the window,
  with an overflow check.
- **Badges rendered monospaced** because tags were wrapped in backticks. Tags are plain text now (backticked tags are
  still accepted).
- **`scan_context.py`**: `ARR` matched inside "array", "arrive", "carry"; `DOC_PATTERNS.match` missed
  `business-plan.md` and friends; excerpts were mostly badges and install commands; `#` lines inside code fences became
  headings; output order was non-deterministic; manifests were dumped raw.

### Rules that were written but not enforced, now enforced

Proprietary-AI moat, ask without milestones, disclaimers/SWOT, hockey-stick financials, buried traction, status-quo
competitor, top-down market arithmetic. Indonesian decks used to skip every pattern check; patterns now run in English
**and** the deck language. Word-count loopholes closed (labels capped, headlines and table cells capped, tables counted).
Speaker notes are measured in words (40-110), not characters.

### Provenance redesign

- Four tags: `VERIFIED` (with source), `SOURCED` (name + year), `BOTTOMS-UP` (formula visible), `ASSUMPTION`.
  `FOUNDER-INPUT` is deprecated (it meant two things); it is read as `ASSUMPTION` with a warning.
- Template no longer pre-tags claims as verified.
- Every line containing a number needs a tag; traction numbers must be `VERIFIED`; headline numbers must appear in the body.
- Audit mode (badges, notes) versus share mode (clean, refuses `[ASSUMPTION]`).

### New

- Profiles: `standard`, `pre-revenue`, `teaser`, `demo-day`, plus custom JSON with `extends`.
- Arithmetic checks (TAM/SAM/SOM, financial table, use of funds) with English and Indonesian number formats.
- `--outline` (headline read-through), `--checklist` (assumptions and sources), `--json`, `--ignore`, `--strict`.
- `render_deck.py`: light/dark/auto theme, brand accent, font, logo, `stats` layout, images, speaker-script export,
  `--format marp` for PDF/PPTX via Marp CLI.
- `scan_context.py`: parsed manifests, docx text, line-level metric signals with file and line, git evidence,
  prompt-injection and secret redaction, `.env`/key files never opened.
- Two fully filled example decks (English, Indonesian) and a test suite that mutates them (49 tests, including an
  optional real-browser check).

### Migrating a 0.1.0 deck

1. Headings: `## Slide 2 - Problem: ...` -> `## Problem: ...`.
2. Notes: `<!-- _notes: ... -->` still works; plain `<!-- ... -->` is preferred.
3. Tags: remove backticks around tags; replace `[FOUNDER-INPUT]` by `[VERIFIED: source]` (a fact) or `[ASSUMPTION]`.
4. Diagram: ` ```mermaid ` chains are converted automatically, but prefer ` ```flow ` with `A -> B -> C`.
5. Provenance column in tables: put the tag in the row instead (end of the first cell or any cell).
6. Re-run `validate_deck.py deck.md --checklist` and work through the output.
