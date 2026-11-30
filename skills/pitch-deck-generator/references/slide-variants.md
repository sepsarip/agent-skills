# Slide variants and special cases

Use these when the plain template does not fit. Blocks preceded by a `variant:` comment are validated by
`tests/run_tests.py`: each one replaces the named slide(s) in `assets/example-deck.en.md` and must pass the
`standard` profile, so they are safe to copy.

## 1. Pre-revenue traction

Rename nothing; the label stays `Traction` (the validator needs it) or use `Early validation`. Digits are allowed only
when `[VERIFIED: source]`.

With verified numbers:

<!-- variant: replace=traction -->
```markdown
## Traction: Three Signed Pilots and 11 Letters of Intent Before Launch

* **Interviews**: 40 shipper interviews completed [VERIFIED: interview log, 2026]
* **Pilots**: 3 signed pilots, 11 letters of intent [VERIFIED: signed documents, 2026]
* **Waitlist**: 210 shippers on the waitlist [VERIFIED: waitlist export, Oct 2026]

<!-- We are pre-revenue, and I want to be clear about that. What we do have is proof of demand. We completed forty interviews with shipper finance teams, three of them signed paid pilots starting next quarter, and eleven more signed letters of intent. Two hundred ten shippers joined the waitlist without any paid marketing. This is the evidence that the pain is real before we scale. -->
```

With nothing verified yet (no digits, flagged for the founder; this is a draft that cannot be shared until resolved):

<!-- variant: replace=traction -->
```markdown
## Traction: Prototype Is Live With Design Partners and No Revenue Yet

* **Status**: Working prototype in daily use by design partners [ASSUMPTION: confirm with founder]
* **Next**: First paid pilots planned after launch [ASSUMPTION: confirm with founder]

<!-- We are early, and I would rather say so than dress it up. We have a working prototype that design partners are using day to day, and the feedback so far is shaping what we build next. We have no revenue yet. The first paid pilots are planned right after launch, and the next slide shows what we expect those to prove. -->
```

## 2. Market formulas that are not "customers x ACV"

The market table needs a formula of two or more factors, written with `×` (or `x`, `*`). **Write percentages as decimals
inside formulas** (`0.12`, not `12%`) so the arithmetic can be checked.

**B2C / prosumer: users x price x months**

<!-- variant: replace=market -->
```markdown
## Market: A $72M Serviceable Market, $3.6M Reachable by Year 3

| Segment | Scope | Formula | Value |
| :--- | :--- | :--- | :--- |
| **TAM** | US freelance designers | 2,000,000 × $10 × 12 | $240M [BOTTOMS-UP] |
| **SAM** | Designers on our two target platforms | 600,000 × $10 × 12 | $72M [BOTTOMS-UP] |
| **SOM (Yr 3)** | Paying users we can win | 30,000 × $10 × 12 | $3.6M [BOTTOMS-UP] |

<!-- This is a consumer subscription, so we size it the same way a consumer investor would. Two million freelance designers in the United States, each paying ten dollars a month, is a two hundred forty million dollar ceiling. Our two launch platforms reach six hundred thousand of them. Thirty thousand paying users in three years is our realistic target, which is about three point six million dollars a year. -->
```

**Marketplace: GMV x take rate**

<!-- variant: replace=market -->
```markdown
## Market: A $144M Take-Rate Market, $7.2M Reachable by Year 3

| Segment | Scope | Formula | Value |
| :--- | :--- | :--- | :--- |
| **TAM** | Annual home-services GMV, US | $5B × 0.12 take rate | $600M [BOTTOMS-UP] |
| **SAM** | GMV in our launch metros | $1.2B × 0.12 take rate | $144M [BOTTOMS-UP] |
| **SOM (Yr 3)** | GMV we can route | $60M × 0.12 take rate | $7.2M [BOTTOMS-UP] |

<!-- For a marketplace, revenue is the slice we take of the money that flows through, so we size gross merchandise value and multiply by our twelve percent take rate. Home services is a five billion dollar flow in the United States. Our launch metros carry one point two billion of it. Routing sixty million dollars of jobs by year three yields about seven million in revenue. -->
```

## 3. Fewer than 12 slides

`standard` needs 10-12 slides and nine required roles; `whynow`, `model` and `financials` are optional. To reach 10 or 11:

- **Merge Business Model into Financials** (below). Pricing and margin become one bullet above the table.
- **Drop Why Now** only if there is no real catalyst; put the timing argument in the Problem slide's speaker notes.
- Never merge Problem and Solution (they must mirror each other) or drop Competition.

<!-- variant: replace=model,financials -->
```markdown
## Financials: $30k Contracts at 74% Margin Take ARR to $7.8M by Year 3

* **Pricing**: $30k average contract, 74% gross margin [VERIFIED: pilot contracts, 2026]

| Metric | Year 1 | Year 2 | Year 3 |
| :--- | :--- | :--- | :--- |
| **Customers** [BOTTOMS-UP] | 30 | 110 | 260 |
| **ARR** [BOTTOMS-UP] | $0.9M | $3.3M | $7.8M |
| **Net burn per month** [ASSUMPTION] | $95k | $210k | $330k |

ARR = customers × $30k ACV [BOTTOMS-UP]

<!-- Pricing and the three-year plan fit on one slide. Customers pay an average of thirty thousand dollars a year, and our gross margin is about seventy-four percent. Each year's recurring revenue is just customers multiplied by that contract value, growing from thirty customers to two hundred sixty. Monthly burn is our best current estimate and will be refined with the hiring plan. -->
```

## 4. Optional slide types (roles `gtm`, `roadmap`, `demo`, `customers`, `technology`)

Any label the role table does not know becomes a `custom` role and is accepted; known optional labels get the same
structure checks (headline, notes, density, tags) without extra arithmetic.

```markdown
## Go-to-Market: Three Partner Channels Reach Our 5,200 Serviceable Shippers

* **Channel**: Freight forwarders resell us to their shippers [VERIFIED: signed partner letters, 2026]
* **Motion**: Outbound to finance leaders, 14 calls per week [VERIFIED: CRM export, Oct 2026]
```

```markdown
## Demo: Upload an Invoice and See the Overcharge in 30 Seconds

![Dashboard screenshot](assets/dashboard.png)

* **Result**: Disputes drafted with evidence attached [VERIFIED: founder brief]
```

Images are embedded as data URIs by `render_deck.py` (png, jpg, gif, webp, svg; up to 3 MB each; local paths only,
remote URLs are blocked by the page's security policy and flagged by the validator).

## 5. Layouts

- `<!-- _class: lead -->` on slide 1 (title layout; the template already does this).
- `<!-- _class: stats -->` before a heading turns labelled bullets into big-number cards in the HTML deck and in the
  Marp template's CSS. Best for Traction: `* **ARR**: $180k [VERIFIED: ...]`.
- `<!-- _backgroundColor: ... -->` and other Marp directives are passed through to the Marp export and ignored by the HTML deck.

## 6. Indonesian decks

Set `lang: id` in the front matter (or pass `--lang id`). Labels and number formats:

| English label | Indonesian label |
|---|---|
| Purpose, Problem, Solution | Tujuan, Masalah, Solusi |
| Why Now, Market, Product | Mengapa Sekarang, Pasar, Produk |
| Traction, Business Model | Traksi, Model Bisnis |
| Competition, Team | Kompetisi, Tim |
| Financials, Ask | Keuangan, Permintaan |

- Money: `Rp 180 juta`, `Rp 21,6 miliar`, `Rp 1,4 miliar`. Thousands use a dot (`3.200`), decimals a comma (`21,6`).
  `M` after a number means *miliar* in Indonesian decks (`Rp 2,4 M`); prefer the word to avoid confusion.
- Table headers: `Segmen | Cakupan | Rumus | Nilai`; keep `TAM / SAM / SOM`, `SOM (Thn 3)`; financial table rows
  `Pelanggan`, `ARR`, `Margin kotor`, `Burn per bulan`.
- Red-flag phrases are checked in Indonesian **and** English, because decks mix both.
- Speaker notes are written the way the founder would say them in Indonesian, with numbers spelled out.
- For FX-dependent checks (strong traction at $1M ARR) the profile assumes 16,000 IDR per USD; override with a custom
  profile's `finance.fx_idr_per_usd`.

## 7. Custom profiles

```json
{
  "extends": "standard",
  "min_slides": 8,
  "max_slides": 12,
  "required_roles": ["purpose", "problem", "solution", "traction", "team", "ask"],
  "limits": { "words_per_slide": 55, "notes_min_words": 30 },
  "checks": { "buzzwords": false }
}
```

Save as `my-profile.json` and pass `--profile my-profile.json` to the validator and renderer.
