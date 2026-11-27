---
project_name: "<Product name>"
version: "0.1"
date: "<YYYY-MM-DD>"
language: en          # en or id; section headings and story phrasing follow it
status: Draft
---
# User Requirements Specification: <Product name>

<!-- Everything inside HTML comments is ignored by the linter and the renderer.
     Delete the guidance comments in the final file. Do not rename the five numbered sections. -->

## 1. Introduction
### 1.1 Purpose
<Who needs what, in two sentences. Problem domain only.>

### 1.2 Scope
In scope: <...>. Out of scope: <...>.

### 1.3 Definitions
| Term | Meaning |
|---|---|
| <Product> | <The name used as the subject of EARS statements, never the bare word "system"> |

## 2. General Description
### 2.1 Actors
<!-- Every story role must appear here. Human operational roles or named external business systems only. -->
| Actor | Type | Description |
|---|---|---|
| <Role> | Human / External system | <Who they are and why they use the product> |

### 2.2 Operating Context
<Where, on what devices, under which business or regulatory constraints. Facts from evidence only.>

### 2.3 Evidence Base
<List the evidence IDs or source documents this URS rests on. Unknowns go to the decisions list, not here.>

## 3. User Requirements Specification
### 3.1 <Capability group>
#### [US-001] <Short title>
**As a** <Role from 2.1>, **I want to** <one action and one object>, **so that** <business value>.

- **EARS:** WHEN <trigger>, the <Product> SHALL <observable action> <measurable constraint>.
- **Provenance:** [A2: Verified Source]
- **Source:** E-001
- **Acceptance Criteria:**
  - **AC-001.1** [Happy] Given <state>, When <actor action>, Then <observable result>.
  - **AC-001.2** [Negative] Given <state>, When <invalid action>, Then <observable rejection>.
  - **AC-001.3** [Boundary] Given <state>, When <value at the limit>, Then <observable result>.
<!-- A1 stories use `- **Rationale:** <domain rule>` instead of Source. A0 stories need neither, but any
     unknown number is written `[TBD: Requires Numerical Confirmation]`. 3 to 7 ACs per story; tag each AC
     [Happy] [Negative] [Boundary] [State] or [Edge]; cover Happy + Negative + one of Boundary/State/Edge. -->

## 4. User-Centric Non-Functional Requirements
#### [NFR-001] <Quality the user feels: speed, availability, accessibility, language, currency, ...>
- **EARS:** The <Product> SHALL <behaviour> <number and unit, or [TBD: Requires Numerical Confirmation]>.
- **Provenance:** [A2: Verified Source]
- **Source:** E-002

## 5. Requirements Traceability Matrix
| Req ID | Actor | Provenance | Evidence or rationale |
|---|---|---|---|
| US-001 | <Role> | A2 | E-001 |
| NFR-001 | <Role> | A2 | E-002 |
