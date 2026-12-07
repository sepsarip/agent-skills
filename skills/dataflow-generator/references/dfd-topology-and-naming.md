# Yourdon/DeMarco & Gane/Sarson DFD Topology & Naming Standards

Read this before drafting. The numbered rules below are what `scripts/validate_dfd.py` enforces; when a finding is unclear, look the code up in `validator-rules.md`.

## Contents
1. Translation rules (URS → DFD)
2. Naming grammar and numbering
3. Permissible connectivity matrix
4. Topological anomalies
5. Modeling patterns that keep the graph valid
6. Common pitfalls

---

## 1. Deterministic Translation Rules (URS to DFD)
| DFD Element | Prefix | Extraction Rule from URS | Abstraction & Grouping Strategy |
| :--- | :--- | :--- | :--- |
| **External Entity ($EE$)** | `ACT-XX` | `"As a [Role]"`, plus third-party systems named in Acceptance Criteria (payment gateway, email provider, regulator). | Consolidate synonymous human roles (Buyer & Customer $\to$ `ACT-01: Customer`). Third-party systems are separate entities, never folded into a human role. |
| **Process ($P$)** | `P0`, `P1.0`, `P1.1` | `"I want to [Action + Object]"` and Acceptance Criteria workflows. | Aggregate closely related actions under their parent `EPIC-XX`. |
| **Data Store ($DS$)** | `DS-XX` | Persistent business nouns that are *read or written later* ("saved", "history", "can view previous…"). | One canonical repository per entity family (`DS-01: Order Repository`). |
| **Data Flow ($DF$)** | `DF-XX` | User triggers/inputs and observable outputs. | One discrete information packet moving in a **single direction**. |

`parse_urs_context.py` proposes candidates; its "candidate stores" are heuristic - confirm each by reading the story.

---

## 2. Syntactic Naming & Hierarchical Numbering Rules

### A. Naming Grammar
1. **Process ($P$):** `Active Verb + Object Noun Phrase`.
   - ✅ `Verify User Credentials`, `Process Order Payment`, `Generate Monthly Tax Report`
   - ❌ `User Login` (actor + noun), `Data Processing` (vague noun), `Database Storage` (noun)
2. **Data Flow ($DF$) & Data Store ($DS$):** `Noun / Noun Phrase` - no verbs, no control flags.
   - ✅ `Login Credentials`, `Payment Invoice`, `Customer Profile Records`
   - ❌ `Send OTP to User` (verb), `Process Payment` (a process name), `True/False Flag` (control signal, not data)
3. The same flow keeps the **same ID and the same name** at every level and in every section. Renaming in one place is the most common source of validator findings.

### B. Hierarchical Numbering
- **Level 0:** a single process `P0: <System Name>`.
- **Level 1:** `P1.0`, `P2.0`, ... - between 5 and 9 is the 7±2 target, **9 is the hard maximum**. Fewer than 5 is fine for a small system: the validator only warns, and padding with invented processes is worse than a short diagram.
- **Level 2 (if you decompose):** `P1.1`, `P1.2`, ...

---

## 3. Permissible Graph Connectivity Matrix
Model the DFD as a directed multigraph $G = (V, E)$, $V = EE \cup P \cup DS$. Every edge $(u, v)$ must obey:

| Source ↓ / Target → | External Entity ($EE$) | Process ($P$) | Data Store ($DS$) |
| :--- | :--- | :--- | :--- |
| **External Entity ($EE$)** | ❌ System boundary bypass | ✅ External input | ❌ Direct storage access |
| **Process ($P$)** | ✅ External output | ✅ Inter-process flow | ✅ Write / update |
| **Data Store ($DS$)** | ❌ Direct exposure | ✅ Read / fetch | ❌ Direct store sync |

Level 0 contains only `P0` and external entities - no stores, no other processes.

---

## 4. Mathematical Definitions of Topological Anomalies
1. **Black hole:** $\text{deg}^-(p) \ge 1 \land \text{deg}^+(p) = 0$ - consumes, never emits.
2. **Miracle:** $\text{deg}^-(p) = 0 \land \text{deg}^+(p) \ge 1$ - emits without any trigger or fetch.
3. **Grey hole:** the inputs cannot logically produce the outputs:
   $$\bigcup_{e \in I(p)} \text{Attr}(e) \not\supseteq \text{RequiredAttr}\Big(\bigcup_{e \in O(p)} \text{Attr}(e)\Big)$$
   The validator approximates this from the Data Dictionary: an output attribute must appear in some input of the same process, or be marked `(Type, generated)` / `(Type, derived)`. It is a **warning**: attribute names are text, so synonyms (`amount` vs `total_amount`) look like holes. Rename for consistency rather than silencing it.
4. **Parent-child imbalance:** the external flows of $P_0$ at Level 0 must equal the external flows of all Level 1 processes combined, matched on (flow ID, direction, entity, payload name):
   $$\bigcup_{p \in P_{L1}} I_{ext}(p) = I(P_0) \quad \land \quad \bigcup_{p \in P_{L1}} O_{ext}(p) = O(P_0)$$
   Flows between Level 1 processes or to stores are internal and do **not** appear at Level 0.
5. **Bi-directional / unlabeled edge:** every arrow is `-->` and carries `DF-XX: Payload Name`. `<-->` is forbidden.
6. **Diagram drift:** the Mermaid diagram and the registry table describe the same graph. The table is authoritative; redraw the diagram from it.

---

## 5. Modeling Patterns That Keep the Graph Valid

**Request / response.** A two-way conversation is two flows, each with its own ID and noun name: `DF-03: Payment Charge Request` (P → gateway) and `DF-06: Payment Authorization Result` (gateway → P). Never one double-headed arrow.

**Reading and writing a store.** Reading is a flow `DS → P` (name the data returned: `Stored Order Details`). Writing is `P → DS` (name the data persisted: `Validated Order Record`). The CRUD matrix in Section 5 must agree: `R` ⇔ a `DS → P` flow exists; `C/U/D` ⇔ a `P → DS` flow exists.

**A process that only stores.** It still needs an output (confirmation, status, event) or it is a black hole. Usually the story implies one: the user sees a result, or a downstream process is notified.

**Reference data** (product catalogue, tax tables) read by processes must also be written by *something*. Add the admin/ingest process, or the validator warns the store is never written.

**Authentication.** Credentials in (`$Credentials`), a *token* out. Never route the credential or its hash back to the actor.

**Audit trail.** One `Record Audit Event` process fed by state-changing processes and writing an append-only `Audit Log` store. Audit logs are exempt from the "never read" warning; their existence answers STRIDE **R**.

**Third-party systems** (payment gateway, email service, KYC provider) are external entities in their own right, usually in `TB-01` (or a separate partner zone).

**Error and rejection flows.** Model them only when the URS gives them observable behaviour (a rejection notice, a retry). Do not add an error flow per process by reflex - it multiplies edges without adding requirements.

---

## 6. Common Pitfalls
| Symptom (validator code) | Usual cause | Fix |
| :--- | :--- | :--- |
| `TOPO-MIRACLE` on a "view/report" process | Forgot the store read | Add `DS → P` flow |
| `TOPO-BLACKHOLE` on a "record/save" process | No confirmation or downstream event | Add the output the story implies |
| `BALANCE-ORPHAN` | Actor flow added at Level 1 only | Add it to Level 0 and Section 1, or route via a process |
| `MERMAID-DRIFT` after an edit | Edited one representation | Re-derive the diagram from the registry |
| `STORE-CRUD` | CRUD written from memory | Regenerate from the registry |
| `GREY-HOLE` on IDs/timestamps | Process generates them | Mark `(Type, generated)` |
| `TRACE-PROCESS-ORPHAN` | Process invented without a story | Trace to a story, or delete |
