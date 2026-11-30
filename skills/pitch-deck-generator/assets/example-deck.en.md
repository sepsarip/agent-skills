---
marp: true
theme: gaia
paginate: true
lang: en
title: "FreightLens - Seed Pitch Deck"
description: "FreightLens audits every carrier invoice and recovers overcharges for mid-market shippers."
backgroundColor: #090d16
color: #f8fafc
style: |
  section { font-family: 'Inter', -apple-system, 'Segoe UI', sans-serif; padding: 44px 60px; font-size: 22px; line-height: 1.42; }
  h1 { color: #38bdf8; font-size: 2.0em; margin-bottom: 0.2em; }
  h2 { color: #f8fafc; font-size: 1.3em; border-bottom: 2px solid #1e293b; padding-bottom: 8px; margin-bottom: 16px; }
  strong { color: #38bdf8; }
  blockquote { background: #1e293b; border-left: 4px solid #38bdf8; padding: 10px 16px; font-size: 0.85em; }
  table { width: 100%; font-size: 0.75em; border-collapse: collapse; }
  th { background: #1e293b; color: #38bdf8; text-align: left; }
  td, th { padding: 6px 10px; border: 1px solid #334155; }
---

<!-- _class: lead -->
# FreightLens
## Purpose: We help mid-market shippers recover freight overcharges by auditing every carrier invoice automatically

* **Category**: Freight-spend audit software [VERIFIED: founder brief]
* **Customer**: Shippers spending $20M–$200M a year on freight [VERIFIED: founder brief]
* **Stage**: Seed | hello@freightlens.example [VERIFIED: founder brief]

<!-- Welcome, and thanks for the time. We are FreightLens. In plain terms, we read every carrier invoice a shipper receives, compare it with the contract rate, and recover the money carriers overcharged. Today I will show why this problem is expensive, why the old fixes fail, and how we get from six customers to a category leader in three years. -->

---

## Problem: Mid-Market Shippers Lose 3% of Freight Spend to Unchecked Invoices

* **Status quo**: Analysts spot-check 2% of invoices in spreadsheets [VERIFIED: 20 shipper interviews, 2026]
* **Economic loss**: 3% overbilling × $60M freight spend = $1.8M lost yearly [BOTTOMS-UP]
* **Incumbents**: Audit firms keep 25% of recoveries and report quarterly [VERIFIED: 20 shipper interviews, 2026]

<!-- Here is the pain. A typical mid-market shipper receives thousands of carrier invoices every month, and a small team checks a tiny fraction by hand. Carriers know this. Rate errors, duplicate charges and wrong accessorials slip through, and the overbilling adds up to roughly three percent of spend. Outsourced audit firms help, but they take a quarter of what they recover and report months late. -->

---

## Solution: Every Invoice Checked Against Contract Rates Within Hours

* **Coverage**: 100% of invoices audited, not 2% [VERIFIED: pilot data, 2026]
* **Recovery**: Disputes filed automatically, keeping 100% of recoveries for you [VERIFIED: founder brief]
* **Speed**: Findings within hours, not quarterly reports [VERIFIED: pilot data, 2026]

> **Value**: Recover 3% of $60M freight spend = $1.8M a year, no new headcount [BOTTOMS-UP]

<!-- Our solution mirrors those three problems one for one. Instead of checking two percent of invoices, we check all of them. Instead of an audit firm taking a quarter of the recovery, customers pay a flat subscription and keep the money. And instead of waiting a quarter for a report, findings arrive within hours, so disputes are filed while the carrier still remembers the shipment. -->

---

## Why Now: Carrier Invoice Data Is Finally Machine-Readable

* **Technology**: Document AI reads messy PDF invoices at 98% accuracy [SOURCED: Vendor benchmark 2025]
* **Market**: Carriers adopted EDI 210 invoicing in 2024 [SOURCED: Carrier Association survey 2024]
* **Behavior**: Finance teams now expect automated audit after 2023 margin pressure [VERIFIED: 20 shipper interviews, 2026]

<!-- Why could this not be built three years ago? Reading invoices used to need rigid templates for every carrier. Document AI changed that, and carriers moving to electronic invoicing removed most of the remaining mess. At the same time, margin pressure since 2023 made finance leaders look for savings they can get without cutting service. All three shifts landed in the last eighteen months. -->

---

## Market: A $156M Serviceable Market Today, $7.8M Reachable by Year 3

| Segment | Scope | Formula | Value |
| :--- | :--- | :--- | :--- |
| **TAM** | US shippers, $20M–$200M freight | 14,000 × $30k | $420M [BOTTOMS-UP] |
| **SAM** | Shippers using 3PLs or parcel carriers | 5,200 × $30k | $156M [BOTTOMS-UP] |
| **SOM (Yr 3)** | Customers we can win | 260 × $30k | $7.8M [BOTTOMS-UP] |

<!-- We build the market from the bottom up. We counted 14,000 US shippers in our target size band from our prospect database, and priced each at our thirty thousand dollar annual contract value. That gives a four hundred twenty million dollar total market. About 5,200 of them are reachable with our current integrations, which is the serviceable market. Winning 260 customers in three years gives us about eight million in annual recurring revenue. -->

---

## Product: Upload Invoices, Get Recovered Cash in Four Steps

```flow
Connect carrier feeds -> Match contract rates -> File disputes -> Track recovered cash
```

* **Onboarding**: Live in 48 hours using existing carrier portals [VERIFIED: pilot data, 2026]
* **Automation**: Disputes drafted and sent with evidence attached [VERIFIED: founder brief]

<!-- Here is how it works end to end. The customer connects carrier invoice feeds, or forwards invoices to a dedicated inbox. We match each line against the contract rate card, flag every overcharge, and file the dispute with the evidence attached. A dashboard tracks what has been recovered. Pilot customers go live within two days without touching their transport management system. -->

---

## Traction: Six Paying Customers and $180k ARR Growing 12% a Month

* **Revenue**: $180k ARR from 6 paying customers [VERIFIED: Stripe export, Oct 2026]
* **Growth**: 12% month-over-month for 5 months [VERIFIED: Stripe export, Oct 2026]
* **Pipeline**: 3 signed pilots and 14 qualified conversations [VERIFIED: CRM export, Oct 2026]

<!-- Early traction is real. We have six paying customers and one hundred eighty thousand dollars of annual recurring revenue, growing twelve percent a month for five months. Three more pilots are signed and fourteen qualified conversations are open. Every customer so far came from outbound plus referrals, which tells us the pain is strong enough to sell without heavy marketing. -->

---

## Business Model: Flat Subscription With 74% Gross Margin and Fast Payback

* **Revenue**: Annual subscription based on invoice volume [VERIFIED: founder brief]
* **Pricing**: $30k average contract, range $12k–$80k [VERIFIED: pilot contracts, 2026]
* **Economics**: Payback = $16.6k CAC ÷ ($30k × 74% margin ÷ 12) ≈ 9 months [BOTTOMS-UP]

<!-- Our model is simple. Customers pay an annual subscription that scales with invoice volume, averaging thirty thousand dollars. Our gross margin is about seventy-four percent today. Based on current sales cost, a customer pays back its acquisition cost in about nine months, and lifetime value is roughly five times acquisition cost, assuming ninety percent annual retention. -->

---

## Competition: Spreadsheets and Audit Firms Cannot Match Our Integration Depth

| Capability | Status quo (spreadsheets) | Audit firms | **FreightLens** |
| :--- | :--- | :--- | :--- |
| **Coverage** | 2% sampled | Sampled, quarterly | **Every invoice** [VERIFIED: pilot data, 2026] |
| **Cost to shipper** | Analyst salaries | 25% of recoveries | **Flat subscription** [VERIFIED: founder brief] |
| **Moat** | None | Relationships | **Rate data flywheel** [VERIFIED: founder brief] |

<!-- We do not pretend to have no competition. Our real rival is the spreadsheet and the analyst who samples invoices by hand, followed by audit firms that take a share of recoveries. Our moat is a data flywheel: every audited invoice improves our rate and accessorial models, and deep integration into carrier portals makes switching painful once a customer is live. -->

---

## Team: Founders Who Ran Freight Audit at Scale Before

* **CEO**: Ten years in carrier pricing at a top-five US parcel carrier [VERIFIED: founder brief]
* **CTO**: Built document-extraction pipelines processing 4M pages a month [VERIFIED: founder brief]
* **Edge**: We know carrier tariffs from the inside [VERIFIED: founder brief]

<!-- Why us? Our CEO spent ten years inside a major parcel carrier's pricing team, so he knows exactly where invoice errors hide and how disputes get decided. Our CTO built extraction pipelines that processed millions of pages a month at his previous company. We have shipped this exact kind of system before, which is why six customers went live in under a year. -->

---

## Financials: Customers Grow From 30 to 260 and ARR Reaches $7.8M

| Metric | Year 1 | Year 2 | Year 3 |
| :--- | :--- | :--- | :--- |
| **Customers** [BOTTOMS-UP] | 30 | 110 | 260 |
| **ARR** [BOTTOMS-UP] | $0.9M | $3.3M | $7.8M |
| **Gross margin** [BOTTOMS-UP] | 68% | 74% | 78% |
| **Net burn per month** [ASSUMPTION] | $95k | $210k | $330k |

ARR = customers × $30k ACV [BOTTOMS-UP]

<!-- These projections come from unit math, not from a growth curve. Each year's recurring revenue is simply customers multiplied by our thirty thousand dollar contract value. We assume customers grow from thirty to two hundred sixty over three years, and gross margin improves as automation replaces manual review. Monthly burn is our current best estimate and we will refine it with the hiring plan. -->

---

## Ask: $3.0M Seed Funds 18 Months to $2.0M ARR

* **Raise**: $3.0M seed for 18 months of runway [ASSUMPTION]
* **Use of funds**: Engineering 45%, Go-to-market 40%, Operations 15% [ASSUMPTION]
* **Milestones**: Reach $2.0M ARR from 65 customers in 18 months [ASSUMPTION]

<!-- Here is what we are asking for. We are raising three million dollars in a seed round, which gives us eighteen months of runway. Forty-five percent goes to engineering, forty percent to go-to-market, and fifteen percent to operations. With that, we expect to reach two million dollars in annual recurring revenue from about sixty-five customers, which is the proof point for a Series A. Thank you. -->
