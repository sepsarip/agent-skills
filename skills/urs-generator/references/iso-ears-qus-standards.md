# Writing standard: ISO 29148, EARS and QUS

`scripts/urs_lib.py` enforces what is described here. Rules marked **[lint]** fail the validator; **[review]** rules need your judgement because no script can check them.

## 1. Normative keywords (ISO/IEC/IEEE 29148)
| Keyword | Meaning | Allowed in the EARS line |
|---|---|---|
| `SHALL` | mandatory, verifiable | yes |
| `SHOULD` | desired, not fatal if omitted | yes |
| `MAY` | optional | yes |
| `WILL` | statement of future fact, not testable | **no, on its own** [lint] |

## 2. EARS patterns [lint]
Every story and NFR carries at least one `- **EARS:** ...` line. Keywords in capitals, subject is the product name from Section 1.3 (writing "the system" only draws a warning, but it tells the reader nothing).

| Pattern | Template |
|---|---|
| Ubiquitous | `The <Product> SHALL <action> <object> <measurable constraint>.` |
| Event-driven | `WHEN <trigger>, the <Product> SHALL <action> <object>.` |
| State-driven | `WHILE <state>, the <Product> SHALL <action> <object>.` |
| Unwanted behaviour | `IF <fault>, THEN the <Product> SHALL <action> <object>.` |
| Optional feature | `WHERE <feature enabled>, the <Product> SHALL <action> <object>.` |

The subject of the EARS line is the product. This is not a contradiction of the "no system role" rule: that rule is about who the story is *for* (the `As a` role), never about who performs the behaviour.

## 3. User story (QUS) [lint]
`**As a** <role>, **I want to** <one verb + one object>, **so that** <business value>.`
Indonesian: `Sebagai <peran>, saya ingin <aksi>, agar <nilai>.`

* Atomicity: no `and`, `as well as`, `along with`, `&`, `serta`, `dan`, `sekaligus` in the action. Two actions are two stories. If an entity name contains "and", quote it: `"Terms and Conditions"`.
* Lists and choices (`,` `;` `or` `atau`) in the action raise a warning: check it is really one capability.
* The `so that` clause holds business value only. A second benefit joined with "and" raises a warning because extra capabilities hide there.
* Role must be a named human role or external business system, declared in Section 2.1. "User" alone warns as too generic.

## 4. Acceptance criteria [lint]
* ID `AC-<story number>.<n>` (story US-007 owns `AC-007.1` ...). 3 to 7 distinct IDs per story.
* Tag every AC: `[Happy]`, `[Negative]`, `[Boundary]`, `[State]` or `[Edge]`. A story must cover Happy, Negative and at least one of Boundary, State, Edge.
* Each AC reads Given/When/Then (or IF/WHEN ... THEN). One line is fine; use a fenced `gherkin` block inside the list item when it needs several steps.
* Observable outcomes with numbers ("rejects a 5.1 MB file"), never "works" or "is handled".

## 5. Provenance and evidence [lint]
| Tag | Meaning | Required companion line |
|---|---|---|
| `[A2: Verified Source]` | stated in the source material | `- **Source:** E-004, E-009` (IDs from `scan_context.py`) |
| `[A1: Inferred Domain Rule]` | logically implied by the standard workflow | `- **Rationale:** <why>` |
| `[A0: Candidate Observation]` | assumption awaiting confirmation | none |

Any `[TBD: ...]` forces the story to A0. A number in an A0/A1 story without `[TBD]` raises a warning: it looks invented.

## 6. Non-functional requirements [lint]
Section 4 blocks (`#### [NFR-001]`) need an EARS line with a number and unit or a `[TBD]`, plus provenance. Think of what users feel: response time, availability window, accessibility, language, currency and date formats, data retention they can see.

## 7. Quality checklist
QUS defines 13 criteria; this skill adds Verifiable and Evidentially Grounded.

| # | Criterion | Checked by |
|---|---|---|
| 1 | Well-formed (role, means, end) | [lint] |
| 2 | Atomic | [lint] |
| 3 | Minimal: no implementation notes | [lint] via SRS terms |
| 4 | Conceptually sound: `so that` is business value, not a hidden prerequisite | [lint] warning + [review] |
| 5 | Problem-oriented | [lint] |
| 6 | Unambiguous: no vague words, numbers have units | [lint] |
| 7 | Conflict-free across stories | [review]; use the scanner's conflict list |
| 8 | Full sentence | [review] |
| 9 | Estimatable | [review] |
| 10 | Unique | [lint] warning for same role + action |
| 11 | Uniform | [lint] via fixed format |
| 12 | Independent | [review] |
| 13 | Complete: end-to-end workflow covered | [review] |
| 14 | Verifiable | [lint] ACs must have Then |
| 15 | Evidentially grounded | [lint] |

## 8. The seven anti-patterns
1. **Invented numbers** [lint warning + provenance rules]. Remedy: `[TBD: Requires Numerical Confirmation]` and A0.
2. **Solution bias** [lint]. See `srs-boundary-rules.md`.
3. **Atomicity violation** [lint].
4. **Hidden dependency in `so that`** [lint warning].
5. **Non-user role** [lint].
6. **Vague qualifiers** [lint]: fast, quick, easy, user-friendly, intuitive, secure, robust, efficient, appropriate, optimal, seamless, scalable, flexible, modern, adequate, "as soon as possible", "etc.", "and/or", plus Indonesian cepat, mudah, aman, secepatnya, dll.
7. **Pronouns and agent-less passive** [lint warning] in EARS lines and ACs. Name who acts: "the Portal rejects the file", not "it is rejected".
