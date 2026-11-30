# VC deck benchmarks, red flags and how the validator enforces them

Synthesized from the Sequoia business-plan outline, Y Combinator's seed-deck advice and DocSend's published
pitch-deck research. Read this when drafting (Step 3). It explains the *why* behind the validator's rules so you can
apply judgment where a script cannot.

## 1. How investors actually read a deck

- Investors skim. They read **slide headlines first**, then decide whether to read bullets. So every heading is an
  **action title** that states the conclusion, never a bare label.
  - Bad: `## Problem`
  - Weak: `## Problem: Our Problem`
  - Good: `## Problem: Mid-Market Shippers Lose 3% of Freight Spend to Unchecked Invoices`
- **How long is "a few minutes"?** DocSend publishes this figure repeatedly and it moves with the year and the stage:
  about 2m44s average in its Q3 2021 data, under two minutes for seed decks in 2023, 3m44s in a 2015 study DocSend still
  cites for seed decks, and a 2026 DocSend pre-seed guide quotes 4m10s. Do not quote one number as a constant;
  if you quote it to a founder, give the year. The design constraint is the same in every report: **a deck must work
  when only the headlines are read.**
- DocSend's analysis of successful versus failed decks (reported by TechCrunch, 2019) found that in successful decks no
  single slide hogs attention, while in failed decks investors dwell on product, team and financials. Takeaway used here:
  open with the purpose and the problem, keep the product slide visual and short, and make the story flow.
- Real traction should be seen immediately, not found at slide 11.

**Headline read-through (the automated skim test).** `validate_deck.py --outline` prints only the action titles in order.
If that list does not read as a story, fix the headlines before touching anything else.

## 2. The narrative arc (12 roles, merged to 10-12 slides)

Headings are `## Label: action title`. The label decides the slide's role; aliases in `scripts/langdata.py`
make Indonesian labels work too.

| Role (label) | Job of the slide | Proof it needs | Typical tags |
|---|---|---|---|
| Purpose (slide 1) | `We help <who> <outcome> by <how>`, one sentence, no buzzwords | none | `VERIFIED` |
| Problem | A hair-on-fire pain for a specific customer; why the status quo fails | quantified loss with visible formula | `VERIFIED`, `BOTTOMS-UP` |
| Solution | Three outcomes that mirror the three pains 1:1; benefits, not features | measured pilot result if any | `VERIFIED` |
| Why Now | What changed in the last 6-18 months | dated, sourced catalyst | `SOURCED`, `VERIFIED` |
| Market | TAM / SAM / SOM from customers x ACV | the formula in the table | `BOTTOMS-UP` |
| Product | How it works in 3-4 steps | a `flow` diagram or a screenshot | `VERIFIED` |
| Traction | Hard momentum: ARR/MRR, growth, retention, LOIs, pilots, waitlist | verified numbers only | `VERIFIED` |
| Business Model | Pricing, gross margin, payback | payback as a formula | `VERIFIED`, `BOTTOMS-UP` |
| Competition | Status quo + incumbents on the criteria you win; a real moat | moat named concretely | `VERIFIED` |
| Team | Why this team wins; shipping credentials | founder-stated facts | `VERIFIED` |
| Financials | 3-year customers, ARR, gross margin, burn | every year = customers x ACV | `BOTTOMS-UP`, `ASSUMPTION` |
| Ask | Amount, use of funds %, milestones in 18-24 months | amount, splits adding to 100%, a dated milestone | `ASSUMPTION` until confirmed |

**Traction first**: if ARR is at least $1M or growth is at least 20% a month, move Traction to slide 2 (the validator
errors when strong traction is later than slide 3; thresholds live in the profile's `finance` block).

Slides you may add (roles `gtm`, `roadmap`, `demo`, `customers`, `technology`) or merge are covered in
`slide-variants.md`.

## 3. Profiles

| Profile | Slides | Use for | Differences from `standard` |
|---|---|---|---|
| `standard` | 10-12 | Seed / Series A investor deck | the full set of checks |
| `pre-revenue` | 9-12 | No revenue yet | buried-traction check off; Traction becomes "Early validation" |
| `teaser` | 5-8 | Cold outreach, first-look email | required roles: purpose, problem, solution, traction, team, ask |
| `demo-day` | 6-9 | Accelerator demo day (about 3 minutes spoken) | 35 words per slide, 25-70 word notes |

A custom profile is a JSON file with `"extends": "standard"` and only the keys you change (see `assets/profiles.json`).

## 4. Red flags: what is enforced and how

| # | Red flag | Enforced? | How | Limits |
|---|---|---|---|---|
| 1 | Claiming "no competitors" | Yes | English + Indonesian phrase patterns (`BANNED_NO_COMPETITORS`); competition slide must mention the status quo (warning) | A denial such as "we do not claim to have no competition" is recognized and allowed. Paraphrases can slip through. |
| 2 | Top-down market ("1% of a $50B market") | Yes | Phrase patterns (`BANNED_TOP_DOWN`) **and** market table arithmetic: every TAM/SAM/SOM row needs `customers x ACV` that equals its value within 3% | "3% of $60M freight spend" is correctly left alone. |
| 3 | "Proprietary AI" as the moat | Yes | Phrase patterns (`BANNED_PROPRIETARY_AI`); the moat row must contain a concrete moat keyword (warning) | A keyword does not prove the moat is real. Judge that yourself. |
| 4 | Ask without milestones | Yes | Ask slide needs an amount, a use-of-funds split that sums to 100%, and a milestone with a number (and a time horizon, as a warning) | |
| 5 | Disclaimers or SWOT | Yes | Phrase patterns; a disclaimer on slides 1-2 is an error, later a warning | |
| 6 | Text walls | Yes | Words per slide, per bullet, per label, per table cell, per headline; labels and tags do not count | Counts words, not density of ideas. |
| 7 | Hockey-stick financials | Yes | Year-3 ARR over year-1 ARR limited to 40x, year-on-year jumps over 5x warned, implied ACV (ARR / customers) drift warned, Y3 ARR compared with the SOM | Cannot tell whether the customer counts are plausible. |
| 8 | Burying real traction | Yes | ARR or MRR (x12) at least $1M, or growth at least 20% month over month, after slide 3 is an error | Reads ARR/MRR and growth phrases; unusual wordings are missed. |

Also checked, because they were rules on paper but never enforced: unreplaced `{{placeholders}}`, TODO/TBD markers,
speaker notes length (about 20-30 seconds), headlines whose numbers are not backed by the body, buzzwords, slide order.

## 5. Writing speaker notes

- 50-80 words (the validator accepts 40-110 on `standard`), plain spoken language, no jargon the founder would not say.
- First sentence = the slide's conclusion. Then one proof. Then the bridge to the next slide.
- Spell numbers the way a person says them. Notes may hold the extra context that does not fit on the slide
  (sources, assumptions behind a projection, what to say if asked about X).
- Notes are never shipped in share mode.

## 6. What no script can judge (check these yourself)

- Is the problem real and urgent for the *named* customer, or just plausible?
- Is the ICP count believable (where did the 14,000 come from) and is the ACV what customers actually pay?
- Does the moat compound over time, or can a funded competitor copy it in a quarter?
- Does the team's history make this specific bet credible?
- Does the ask match the milestones (can $3M plausibly reach the stated ARR)?
