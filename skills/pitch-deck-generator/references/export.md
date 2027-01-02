# Exporting and sharing

## Which file goes to whom

| File | Made by | Audience | Contains |
|---|---|---|---|
| `deck.md` | you (source of truth) | founder, you | tags, sources, speaker notes; edit this, never the HTML |
| `deck.audit.html` | `render_deck.py` (audit mode) | founder, review sessions | provenance badges, legend, speaker-notes drawer, overflow warnings |
| `deck.html` | `render_deck.py --mode share` | investors | slides only; no tags, no notes; `[SOURCED]` shown as a footnote |
| `deck.share.md` | `render_deck.py --mode share --format marp` | Marp CLI | the same clean content as Markdown for PDF/PPTX |
| `script.md` | `render_deck.py --export-notes` | the presenter | the speaker script, with seconds per slide |

**Never send the audit file or `deck.md` to investors.** They contain speaker notes and the list of what is still a guess.

## The HTML deck

One file, no network access, no external fonts or scripts (a Content-Security-Policy pins the single inline script by hash).
It can be emailed, hosted anywhere or opened from disk.

- Keys: Right arrow / Space / Page Down next, Left arrow / Page Up previous, Home / End, **G** overview grid, **S** notes
  (audit), **T** light or dark, **F** fullscreen, **?** help, Esc closes overlays. Swipe works on touch screens.
- A link such as `deck.html#5` opens slide 5; a refresh keeps your place.
- The 16:9 canvas scales to any window. In audit mode a banner lists any slide whose content overflows the canvas.
- **PDF**: use the "Print / PDF" button (or the browser's Print > Save as PDF). The page is sized 1280 x 720 px, one slide
  per page, and the theme's backgrounds are forced on. If your browser still prints white, tick "Background graphics".
  Share-mode print produces a PDF without notes or badges.
- Options: `--theme dark|light|auto`, `--accent "#0f766e"`, `--font "Georgia, serif"`, `--logo logo.png`,
  `--notes-open`, `--template custom.html`. Light theme prints best on paper.
- `--no-csp` removes the security policy if a corporate viewer refuses to run the script.

## Marp CLI (PDF, PPTX)

```bash
python3 "$SKILL_DIR/scripts/render_deck.py" deck.md --output deck.share.md --mode share --format marp
npx @marp-team/marp-cli@4 deck.share.md --pdf  --allow-local-files -o deck.pdf
npx @marp-team/marp-cli@4 deck.share.md --pptx -o deck.pptx
```

Keep `--allow-local-files` scoped strictly to the deck's own workspace directory so local file resolution cannot
read assets outside the founder's project folder (avoid passing untrusted decks with `--allow-local-files`).

Flag names change between Marp CLI versions; confirm with `npx @marp-team/marp-cli --help`. These commands were not run
in the environment this skill was built in (no network), so test them once on a real machine before promising a format.

What the Marp export does for you: removes tags and notes, converts ` ```flow ` blocks to a bold arrow chain (stock Marp
does not draw diagrams, and the old Mermaid block rendered as raw code), drops legacy `Slide N -` numbering, appends a
`Sources:` line from `[SOURCED]` tags, keeps `<!-- _class: ... -->` directives.

What each format loses:

| Format | Loses |
|---|---|
| Interactive HTML | cannot be edited in PowerPoint or Keynote |
| Browser PDF | links still work, but no navigation UI, no notes |
| Marp PDF | the HTML deck's overview grid, themes and overflow checks; uses the Marp `gaia` theme in the front matter |
| Marp PPTX | by default slides are images, not editable text; `--pptx-editable` is experimental and needs LibreOffice. Slide layout differs slightly from the HTML deck |
| Any share-mode file | speaker notes (re-add with `--keep-notes` for your own presenter copy; keep that copy private) |

## Speaker notes in Marp

Notes are plain HTML comments: `<!-- what you say -->`. Marp treats plain comments as presenter notes. Two cautions:

- A comment whose first line starts with a Marp directive name and a colon (`color: ...`, `footer: ...`, `size: ...`) is read as
  a directive, by Marp and by these scripts. Start such a note with a different word.
- The legacy `<!-- _notes: ... -->` form is accepted by these scripts, but Marp may show the `_notes:` text in the presenter
  view or parse it as a directive depending on version. Use plain comments in new decks.

## Before you send anything

1. `validate_deck.py deck.md --mode share` exits 0.
2. Open `deck.html` and click through every slide once (keys: Right arrow, `G`).
3. Check the file name and the document title do not contain the working title or the investor's name.
4. Confirm the founder has the list of `[VERIFIED]` sources to hand (`validate_deck.py --checklist`).
