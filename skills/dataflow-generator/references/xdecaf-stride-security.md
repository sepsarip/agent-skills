# xDECAF Semantic Security & STRIDE Threat Modeling Rules

Read this before drafting Section 6. `scripts/validate_dfd.py` checks the rules marked **(checked)**; the rest are for you to apply.

## 1. Trust Boundaries (`TB-XX`)
Draw a boundary around nodes sharing a privilege level or network perimeter:
- **`TB-01: Untrusted Public Zone`** - external human actors (`ACT-XX`) and third-party systems/webhooks.
- **`TB-02: Application DMZ / Service Boundary`** - core processes (`P1.0 ... Pn.0`).
- **`TB-03: Restricted Persistence Zone`** - data stores (`DS-XX`).
- *(optional)* **`TB-04: Partner Zone`** - split third-party systems out of `TB-01` when they have a different trust level (e.g. contractually bound partner vs. anonymous public).

**Which flows cross a boundary? (checked)** Entities live in TB-01, processes in TB-02, stores in TB-03, so *every flow that touches an external entity or a data store crosses a boundary*; only process→process flows stay inside TB-02. Each crossing flow needs a STRIDE row.

## 2. Data Sensitivity Classification Labels
Every Data Flow and Data Store carries at least one label **(checked)**:
`$Public` · `$Internal` · `$Confidential` (financial/commercial) · `$PII` (GDPR-style personal data) · `$Credentials` (passwords, tokens, keys, session secrets).

**Label propagation (checked).** A store must carry every `$Confidential`/`$PII`/`$Credentials` label carried by a flow written into it - a store cannot be less sensitive than what it holds. A *read* flow may carry fewer labels than its store (e.g. only an order status out of an order record).

## 3. xDECAF Policy Constraints (`neverFlows`)
1. `Data with ($PII or $Credentials) neverFlows StorageNode with $Unencrypted` **(checked)** - the store's encryption cell must state encryption (AES-256, TDE, KMS, "encrypted at rest"); "None" or "unencrypted" fails.
2. `Data with $Credentials neverFlows ExternalEntity (unless hashed/tokenized as a session token)` **(checked)** - a `$Credentials` flow *to* an entity must have `token`, `hash` or `session` in its name or attributes. Credentials flowing *from* a user into the system (login) are fine.

## 4. STRIDE Threat Matrix Across Trust Boundaries
For every boundary-crossing flow, evaluate and record a mitigation:

| STRIDE | Typical target | Failure mechanism | Required control |
| :--- | :--- | :--- | :--- |
| **S** Spoofing | $EE \to P$ | Forged actor identity at the entry point | OAuth2/OIDC, mTLS, signed API token |
| **T** Tampering | any crossing $DF$ | Modification in transit or at rest | TLS 1.3, HMAC signature, integrity checks |
| **R** Repudiation | $P$ that changes state | No immutable audit trail | Append-only audit log store **(checked: one must exist)** |
| **I** Information disclosure | $DS$, or $DF$ with sensitive labels | Sniffing / unauthorized read of `$PII`/`$Confidential` | AES-256 at rest, TLS 1.3 in transit |
| **D** Denial of service | entry process | Request flooding | Rate limiting, throttling, size quotas |
| **E** Elevation of privilege | $P$ | Malformed input triggers unauthorized role | Schema validation, RBAC check in process |

**Format rules (checked):**
- Use the letters `S, T, R, I, D, E` in the category column (not `ID`/`DoS`/`EoP` shorthand in new documents; the linter accepts them).
- Every row has a mitigation. A row may group several flow IDs that share threats and controls (`**DF-07, DF-15**`).
- Entity→process flows should include **S**; flows with `$Confidential/$PII/$Credentials` payloads should include **I** (warning if absent).
- Do not cite a flow ID that does not exist.

## 5. Provenance and the Anti-Hallucination Rule
If the URS does not state an encryption standard or auth protocol, recommend the standard control above and tag it `[ASSUMPTION]` - inline wherever it is used, and once in the **Assumption Register** (Section 6.3) with the reason it was needed. The tag is what lets the reader tell what the requirements said from what the architect inferred. Never present an assumed control as a requirement.
