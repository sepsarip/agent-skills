# Validator codes

`validate_deck.py` prints `ERROR` (fails the run) and `WARNING` (passes, unless `--strict`) lines as
`slide N  CODE: message`. Suppress a code you have consciously rejected with `--ignore CODE[,CODE]`; record why in the
handover. `tests/run_tests.py` checks that every code in the script is listed here.

Level: **E** error, **W** warning, **Es** error only in `--mode share`.

## Structure

| Code | Level | Meaning | Usual fix |
|---|---|---|---|
| `PLACEHOLDER` | E | A `{{PLACEHOLDER}}` is still in the file | fill it or delete the claim (`--allow-placeholders` lints a template) |
| `TODO_MARKER` | E | `TODO`, `TBD`, `FIXME`, `XXX`, lorem ipsum or a `⟦ ⟧` marker is left | finish it |
| `SLIDE_COUNT` | E | Slide count outside the profile's range | merge or add slides (`slide-variants.md` section 3) or pick another profile |
| `ROLE_MISSING` | E | A required role has no slide | add `## Role: action title` (or an alias) |
| `ROLE_DUPLICATE` | W | Two slides share a role | merge them, or rename one label so it becomes `custom` |
| `ORDER` | W | A slide sits after one that normally follows it | reorder, or accept (traction is exempt on slides 1-3) |
| `LEGACY_NUMBERING` | W | Headings start with `Slide N -` | delete the prefix |
| `LEGACY_TAG` | W | `[FOUNDER-INPUT]` found | retag `VERIFIED` or `ASSUMPTION` |

## Headlines and notes

| Code | Level | Meaning | Usual fix |
|---|---|---|---|
| `HEADING_MISSING` | E | Slide has no heading | add one |
| `PURPOSE_STATEMENT` | E | Slide 1 lacks `## Purpose: ...` | write `We help <who> <outcome> by <how>` |
| `HEADING_PASSIVE` | E | Heading is a bare label with no colon | `## Problem: <conclusion with a number>` |
| `HEADING_GENERIC` | E | Title under 4 words, repeats the label, or says nothing | state the conclusion |
| `HEADING_LONG` | E | Headline exceeds the word cap (14) | shorten; details go in the body |
| `HEADLINE_NUMBER_UNBACKED` | E | A number in the headline is not in the body | repeat it in a tagged body line, or remove it |
| `NOTES_MISSING` | E | No speaker notes | add `<!-- 50-80 spoken words -->` |
| `NOTES_SHORT` | E | Notes under the minimum (40 words standard) | write the real 20-30 second script |
| `NOTES_LONG` | W | Notes over the maximum (110 words standard) | tighten |

## Density

| Code | Level | Meaning | Usual fix |
|---|---|---|---|
| `WORDS_SLIDE` | E | Visual body text over the cap (45 words standard) | move prose to notes |
| `WORDS_BULLET` | E | One line over 18 words | split or cut |
| `LABEL_LONG` | E | Bold label over 4 words | shorten the label; labels are not a loophole |
| `WORDS_CELL` | E | A table cell over 12 words | shorten |
| `WORDS_TABLE` | E | Whole table over 80 words | remove rows or columns |
| `FLOW_LONG` | W | A flow lane has more than 6 steps | 3-4 steps |
| `FLOW_LABEL_LONG` | W | A flow step has more than 5 words | shorten |
| `BUZZWORD` | W | Vague hype word ("revolutionary", "best-in-class", "AI-powered") | say what it does, with a number |
| `PRODUCT_NO_FLOW` | W | Product slide has no flow diagram or image | add a ` ```flow ` block |
| `IMAGE_MISSING` | W | Local image file not found | fix the path (relative to `deck.md`) |
| `IMAGE_REMOTE` | W | Image uses an `http(s)` URL | download it; remote images are blocked in the HTML deck |

## Provenance

| Code | Level | Meaning | Usual fix |
|---|---|---|---|
| `TAG_MISSING` | E | A line with a number has no tag | add the tag that is true (`provenance.md` decision tree) |
| `TAG_UNKNOWN` | E | Looks like a tag but misspelled (`[VERIFED]`) | use the suggested spelling |
| `TAG_NO_SOURCE` | E | `[VERIFIED]` without a source | `[VERIFIED: founder brief]` |
| `TAG_SOURCED_NO_REF` | E | `[SOURCED]` without name + year or URL | `[SOURCED: Name 2025]` |
| `BOTTOMSUP_NO_FORMULA` | W | `[BOTTOMS-UP]` line shows no multiplication | show it: `40 hrs × $35 = $1,400` |
| `ASSUMPTION_REMAINS` | Es | An `[ASSUMPTION]` in share mode | confirm and retag, replace, or delete the claim |
| `TRACTION_UNVERIFIED` | E | Traction number tagged other than `VERIFIED` | verify with a source or delete the number |
| `TRACTION_BURIED` | E | Strong traction (ARR >= $1M or >= 20% MoM) after slide 3 | move Traction to slide 2 |

## Arithmetic

| Code | Level | Meaning | Usual fix |
|---|---|---|---|
| `MARKET_NO_FORMULA` | E | A TAM/SAM/SOM row has no `×` formula | write `customers × ACV` |
| `MARKET_MATH` | E | Formula result differs from the value by more than 3% | fix the formula or the value |
| `MARKET_ORDER` | E | SAM > TAM or SOM > SAM | fix the scopes |
| `MARKET_UNCHECKABLE` | W | The formula or value could not be read | use `×` and plain numbers; percentages as decimals |
| `MARKET_NO_TABLE` | W | Market slide has no TAM/SAM/SOM rows | use the table layout (`slide-variants.md` section 2) |
| `FIN_NO_TABLE` | W | No ARR/revenue row on the Financials slide | add a table with an `ARR` row |
| `FIN_HOCKEY` | E | Year-3 ARR over 40x Year-1 | tie every year to customers × ACV |
| `FIN_YOY` | W | ARR jumps more than 5x in one year | explain the driver in notes or smooth it |
| `FIN_ACV_DRIFT` | W | Implied ACV (ARR / customers) swings by more than 2x | fix the table or explain the pricing change |
| `FIN_SOM_EXCEEDED` | W | Year-3 ARR above the SOM | align the two slides |
| `ASK_AMOUNT` | E | No amount in the raise line | state the raise |
| `ASK_FUNDS_MISSING` | E | No use-of-funds split | `Engineering 45%, Sales 40%, Ops 15%` |
| `ASK_FUNDS_SUM` | E | Split does not add to 100% (98-102 accepted) | fix the percentages |
| `ASK_MILESTONE` | E | No milestone with a number | `Reach $2M ARR from 65 customers in 18 months` |
| `ASK_HORIZON` | W | Milestone has no time horizon | add months |

## Red flags

| Code | Level | Meaning | Usual fix |
|---|---|---|---|
| `BANNED_NO_COMPETITORS` | E | "No competitors" (EN/ID) | compare against the status quo |
| `BANNED_TOP_DOWN` | E | "1% of a $50B market" style claim | bottoms-up math |
| `BANNED_PROPRIETARY_AI` | E | "Proprietary AI/algorithm" as the moat | name the data, integration, distribution or switching cost |
| `BANNED_SWOT` | E | A SWOT appears | delete it |
| `BANNED_DISCLAIMER` | E / W | Disclaimer text (E on slides 1-2, W later) | move legal text to the data room |
| `COMPETITION_STATUS_QUO` | W | Competition slide never mentions the status quo | add the status-quo column |
| `MOAT_GENERIC` | W | No concrete moat keyword in the moat row | name the moat |
