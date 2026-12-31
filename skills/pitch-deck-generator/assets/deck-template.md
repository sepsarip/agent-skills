---
marp: true
theme: gaia
paginate: true
size: 16:9
lang: {{LANG}}
title: "{{COMPANY_NAME}} - Pitch Deck"
description: "{{ONE_LINER}}"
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
  section.stats ul { list-style: none; margin-left: 0; display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; }
  section.stats li { background: #111827; border: 1px solid #334155; border-radius: 10px; padding: 14px 16px; }
  section.stats li strong { display: block; font-size: 0.6em; color: #94a3b8; }
---

<!-- _class: lead -->
# {{COMPANY_NAME}}
## Purpose: We help {{TARGET_ICP}} {{OUTCOME}} by {{MECHANISM}}

* **Category**: {{SECTOR_CATEGORY}} [{{TAG: ASSUMPTION | VERIFIED: source | SOURCED: name year | BOTTOMS-UP}}]
* **Customer**: {{TARGET_ICP_DETAIL}} [{{TAG: ASSUMPTION | VERIFIED: source | SOURCED: name year | BOTTOMS-UP}}]
* **Stage**: {{STAGE}} | {{CONTACT_EMAIL}} [{{TAG: ASSUMPTION | VERIFIED: source | SOURCED: name year | BOTTOMS-UP}}]

<!-- {{SLIDE_NOTES: 50-80 words, spoken, plain language. Say what the company does in one sentence and what the next ten minutes will cover.}} -->

---

## Problem: {{PROBLEM_HEADLINE_WITH_A_NUMBER}}

* **{{LABEL_MAX_4_WORDS}}**: {{PAIN_1_STATUS_QUO}} [{{TAG: ASSUMPTION | VERIFIED: source | SOURCED: name year | BOTTOMS-UP}}]
* **{{LABEL}}**: {{PAIN_2_ECONOMIC_LOSS_AS_FORMULA}} [BOTTOMS-UP]
* **{{LABEL}}**: {{PAIN_3_INCUMBENT_FAILURE}} [{{TAG: ASSUMPTION | VERIFIED: source | SOURCED: name year | BOTTOMS-UP}}]

<!-- {{SLIDE_NOTES}} -->

---

## Solution: {{SOLUTION_HEADLINE}}

* **{{LABEL}}**: {{OUTCOME_1_FIXES_PAIN_1}} [{{TAG: ASSUMPTION | VERIFIED: source | SOURCED: name year | BOTTOMS-UP}}]
* **{{LABEL}}**: {{OUTCOME_2_FIXES_PAIN_2}} [{{TAG: ASSUMPTION | VERIFIED: source | SOURCED: name year | BOTTOMS-UP}}]
* **{{LABEL}}**: {{OUTCOME_3_FIXES_PAIN_3}} [{{TAG: ASSUMPTION | VERIFIED: source | SOURCED: name year | BOTTOMS-UP}}]

> **Value**: {{CORE_VALUE_AS_FORMULA}} [BOTTOMS-UP]

<!-- {{SLIDE_NOTES: mirror the three problems one for one}} -->

---

## Why Now: {{WHY_NOW_HEADLINE}}

* **Technology**: {{TECH_CATALYST}} [SOURCED: {{NAME}} {{YEAR}}]
* **Market**: {{MARKET_CATALYST}} [SOURCED: {{NAME}} {{YEAR}}]
* **Behavior**: {{BEHAVIOR_CATALYST}} [{{TAG: ASSUMPTION | VERIFIED: source | SOURCED: name year | BOTTOMS-UP}}]

<!-- {{SLIDE_NOTES: what changed in the last 6-18 months that made this impossible three years ago}} -->

---

## Market: {{MARKET_HEADLINE_WITH_SAM_AND_SOM}}

| Segment | Scope | Formula | Value |
| :--- | :--- | :--- | :--- |
| **TAM** | {{TAM_SCOPE}} | {{N_CUSTOMERS}} × {{ACV}} | {{TAM_VALUE}} [BOTTOMS-UP] |
| **SAM** | {{SAM_SCOPE}} | {{N_CUSTOMERS}} × {{ACV}} | {{SAM_VALUE}} [BOTTOMS-UP] |
| **SOM (Yr 3)** | {{SOM_SCOPE}} | {{N_CUSTOMERS}} × {{ACV}} | {{SOM_VALUE}} [BOTTOMS-UP] |

<!-- {{SLIDE_NOTES: where the customer count comes from; never quote a top-down analyst number as the market}} -->

---

## Product: {{PRODUCT_HEADLINE}}

```flow
{{STEP_1_INPUT}} -> {{STEP_2_ENGINE}} -> {{STEP_3_ACTION}} -> {{STEP_4_OUTCOME}}
```

* **Onboarding**: {{PRODUCT_HIGHLIGHT_1}} [{{TAG: ASSUMPTION | VERIFIED: source | SOURCED: name year | BOTTOMS-UP}}]
* **Automation**: {{PRODUCT_HIGHLIGHT_2}} [{{TAG: ASSUMPTION | VERIFIED: source | SOURCED: name year | BOTTOMS-UP}}]

<!-- {{SLIDE_NOTES}} -->

---

## Traction: {{TRACTION_HEADLINE}}

* **Revenue**: {{TRACTION_METRIC_1}} [{{TAG: ASSUMPTION | VERIFIED: source | SOURCED: name year | BOTTOMS-UP}}]
* **Growth**: {{TRACTION_METRIC_2}} [{{TAG: ASSUMPTION | VERIFIED: source | SOURCED: name year | BOTTOMS-UP}}]
* **Pipeline**: {{TRACTION_METRIC_3}} [{{TAG: ASSUMPTION | VERIFIED: source | SOURCED: name year | BOTTOMS-UP}}]

<!-- {{SLIDE_NOTES: traction numbers are VERIFIED or absent. Pre-revenue? Rename the label to "Early validation" and describe interviews, pilots, waitlist. If ARR is at least $1M or growth is 20% a month, move this slide to position 2.}} -->

---

## Business Model: {{BIZ_MODEL_HEADLINE}}

* **Revenue**: {{REVENUE_MODEL}} [{{TAG: ASSUMPTION | VERIFIED: source | SOURCED: name year | BOTTOMS-UP}}]
* **Pricing**: {{PRICING_TIERS}} [{{TAG: ASSUMPTION | VERIFIED: source | SOURCED: name year | BOTTOMS-UP}}]
* **Economics**: {{PAYBACK_AS_FORMULA}} [BOTTOMS-UP]

<!-- {{SLIDE_NOTES}} -->

---

## Competition: {{MOAT_HEADLINE}}

| Capability | Status quo ({{STATUS_QUO_NAME}}) | {{INCUMBENT_NAME}} | **{{COMPANY_NAME}}** |
| :--- | :--- | :--- | :--- |
| **{{CRITERION_1}}** | {{SQ_1}} | {{INC_1}} | **{{US_1}}** [{{TAG: ASSUMPTION | VERIFIED: source | SOURCED: name year | BOTTOMS-UP}}] |
| **{{CRITERION_2}}** | {{SQ_2}} | {{INC_2}} | **{{US_2}}** [{{TAG: ASSUMPTION | VERIFIED: source | SOURCED: name year | BOTTOMS-UP}}] |
| **Moat** | {{SQ_MOAT}} | {{INC_MOAT}} | **{{DATA_FLYWHEEL_OR_INTEGRATION_OR_DISTRIBUTION}}** [{{TAG: ASSUMPTION | VERIFIED: source | SOURCED: name year | BOTTOMS-UP}}] |

<!-- {{SLIDE_NOTES: name the status quo as the first competitor; the moat is never "our AI"}} -->

---

## Team: {{TEAM_HEADLINE}}

* **{{FOUNDER_1_ROLE}}**: {{FOUNDER_1_BIO}} [{{TAG: ASSUMPTION | VERIFIED: source | SOURCED: name year | BOTTOMS-UP}}]
* **{{FOUNDER_2_ROLE}}**: {{FOUNDER_2_BIO}} [{{TAG: ASSUMPTION | VERIFIED: source | SOURCED: name year | BOTTOMS-UP}}]
* **Edge**: {{TEAM_EDGE}} [{{TAG: ASSUMPTION | VERIFIED: source | SOURCED: name year | BOTTOMS-UP}}]

<!-- {{SLIDE_NOTES}} -->

---

## Financials: {{FINANCIAL_HEADLINE}}

| Metric | Year 1 | Year 2 | Year 3 |
| :--- | :--- | :--- | :--- |
| **Customers** [BOTTOMS-UP] | {{Y1_CUST}} | {{Y2_CUST}} | {{Y3_CUST}} |
| **ARR** [BOTTOMS-UP] | {{Y1_ARR}} | {{Y2_ARR}} | {{Y3_ARR}} |
| **Gross margin** [BOTTOMS-UP] | {{Y1_GM}} | {{Y2_GM}} | {{Y3_GM}} |
| **Net burn per month** [ASSUMPTION] | {{Y1_BURN}} | {{Y2_BURN}} | {{Y3_BURN}} |

ARR = customers × {{ACV}} ACV [BOTTOMS-UP]

<!-- {{SLIDE_NOTES: every year is customers x ACV, not a growth curve}} -->

---

## Ask: {{ASK_HEADLINE_WITH_AMOUNT_AND_MILESTONE}}

* **Raise**: {{RAISE_AMOUNT}} {{ROUND_TYPE}} for {{RUNWAY_MONTHS}} months of runway [ASSUMPTION]
* **Use of funds**: {{FUNDS_1}} {{PCT_1}}%, {{FUNDS_2}} {{PCT_2}}%, {{FUNDS_3}} {{PCT_3}}% [ASSUMPTION]
* **Milestones**: Reach {{MILESTONE_ARR}} from {{MILESTONE_CUSTOMERS}} customers in {{MONTHS}} months [ASSUMPTION]

<!-- {{SLIDE_NOTES}} -->
