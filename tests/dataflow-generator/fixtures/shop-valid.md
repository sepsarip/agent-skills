---
document_id: DFD-SHOP-001
project_name: "Shop Ordering Platform"
source_urs: "URS-SHOP-001"
version: "1.0.0"
date: "2026-12-02"
standard: "Yourdon/DeMarco + xDECAF + STRIDE"
---

# Data Flow Diagram (DFD) Specification: Shop Ordering Platform

## 1. External Entities Mapping (`ACT-XX`)

| Entity ID | Entity Name | Type | Trust Zone | Inbound Flows (System $\to$ Entity) | Outbound Flows (Entity $\to$ System) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **ACT-01** | `Customer` | Human Role | `TB-01: Public` | `DF-02, DF-04` | `DF-01, DF-03` |
| **ACT-02** | `Payment Gateway` | External System | `TB-01: Public` | `DF-05` | `DF-06` |

---

## 2. Context Diagram (DFD Level 0)

### 2.1 Level 0 Mermaid Graph
```mermaid
flowchart LR
  subgraph TB01["TB-01: Untrusted External Zone"]
    ACT01["ACT-01: Customer"]
    ACT02["ACT-02: Payment Gateway"]
  end
  subgraph TB02["TB-02: System Boundary"]
    P0(("P0: Shop Ordering Platform"))
  end
  ACT01 -->|"DF-01: Login Credentials"| P0
  P0 -->|"DF-02: Session Token"| ACT01
  ACT01 -->|"DF-03: Order Request"| P0
  P0 -->|"DF-04: Order Confirmation"| ACT01
  P0 -->|"DF-05: Payment Charge Request"| ACT02
  ACT02 -->|"DF-06: Payment Authorization Result"| P0
```

### 2.2 Level 0 Boundary Flow Registry (Machine-Validated)

<!-- LINTER_TABLE:L0_FLOWS -->
| Flow ID | Source ID | Source Type | Target ID | Target Type | Payload Name (Noun Phrase) | Crosses TB |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **DF-01** | `ACT-01` | `EE` | `P0` | `P` | `Login Credentials` | `TB-01 -> TB-02` |
| **DF-02** | `P0` | `P` | `ACT-01` | `EE` | `Session Token` | `TB-02 -> TB-01` |
| **DF-03** | `ACT-01` | `EE` | `P0` | `P` | `Order Request` | `TB-01 -> TB-02` |
| **DF-04** | `P0` | `P` | `ACT-01` | `EE` | `Order Confirmation` | `TB-02 -> TB-01` |
| **DF-05** | `P0` | `P` | `ACT-02` | `EE` | `Payment Charge Request` | `TB-02 -> TB-01` |
| **DF-06** | `ACT-02` | `EE` | `P0` | `P` | `Payment Authorization Result` | `TB-01 -> TB-02` |

---

## 3. DFD Level 1 Decomposition (Functional Grouping by Epic)

### 3.1 Level 1 Master Mermaid Graph ($7 \pm 2$ Processes)
```mermaid
flowchart TB
  subgraph TB01["TB-01: External Zone"]
    ACT01["ACT-01: Customer"]
    ACT02["ACT-02: Payment Gateway"]
  end
  subgraph TB02["TB-02: Application Processing Zone"]
    P10(("P1.0: Authenticate Customer"))
    P20(("P2.0: Validate Order Request"))
    P30(("P3.0: Process Order Payment"))
    P40(("P4.0: Issue Order Confirmation"))
    P50(("P5.0: Record Audit Event"))
  end
  subgraph TB03["TB-03: Restricted Persistence Zone"]
    DS01[("DS-01: Customer Account Records")]
    DS02[("DS-02: Order Repository")]
    DS03[("DS-03: Audit Log")]
  end
  ACT01 -->|"DF-01: Login Credentials"| P10
  DS01 -->|"DF-07: Stored Credential Hash"| P10
  P10 -->|"DF-15: Login Attempt Record"| DS01
  P10 -->|"DF-02: Session Token"| ACT01
  P10 -->|"DF-08: Authenticated Customer Identity"| P20
  ACT01 -->|"DF-03: Order Request"| P20
  P20 -->|"DF-09: Validated Order Record"| DS02
  P20 -->|"DF-10: Payment Due Summary"| P30
  P30 -->|"DF-05: Payment Charge Request"| ACT02
  ACT02 -->|"DF-06: Payment Authorization Result"| P30
  P30 -->|"DF-11: Payment Status Record"| DS02
  P30 -->|"DF-13: Audit Event"| P50
  P50 -->|"DF-14: Audit Log Entry"| DS03
  DS02 -->|"DF-12: Stored Order Details"| P40
  P40 -->|"DF-04: Order Confirmation"| ACT01
```

### 3.2 Level 1 Complete Graph Edge Registry (Machine-Validated)

<!-- LINTER_TABLE:L1_FLOWS -->
| Flow ID | Source ID | Source Type | Target ID | Target Type | Payload Name (Noun Phrase) | Mapped Epic |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **DF-01** | `ACT-01` | `EE` | `P1.0` | `P` | `Login Credentials` | `EPIC-01` |
| **DF-07** | `DS-01` | `DS` | `P1.0` | `P` | `Stored Credential Hash` | `EPIC-01` |
| **DF-15** | `P1.0` | `P` | `DS-01` | `DS` | `Login Attempt Record` | `EPIC-01` |
| **DF-02** | `P1.0` | `P` | `ACT-01` | `EE` | `Session Token` | `EPIC-01` |
| **DF-08** | `P1.0` | `P` | `P2.0` | `P` | `Authenticated Customer Identity` | `EPIC-01` |
| **DF-03** | `ACT-01` | `EE` | `P2.0` | `P` | `Order Request` | `EPIC-02` |
| **DF-09** | `P2.0` | `P` | `DS-02` | `DS` | `Validated Order Record` | `EPIC-02` |
| **DF-10** | `P2.0` | `P` | `P3.0` | `P` | `Payment Due Summary` | `EPIC-03` |
| **DF-05** | `P3.0` | `P` | `ACT-02` | `EE` | `Payment Charge Request` | `EPIC-03` |
| **DF-06** | `ACT-02` | `EE` | `P3.0` | `P` | `Payment Authorization Result` | `EPIC-03` |
| **DF-11** | `P3.0` | `P` | `DS-02` | `DS` | `Payment Status Record` | `EPIC-03` |
| **DF-13** | `P3.0` | `P` | `P5.0` | `P` | `Audit Event` | `EPIC-04` |
| **DF-14** | `P5.0` | `P` | `DS-03` | `DS` | `Audit Log Entry` | `EPIC-04` |
| **DF-12** | `DS-02` | `DS` | `P4.0` | `P` | `Stored Order Details` | `EPIC-02` |
| **DF-04** | `P4.0` | `P` | `ACT-01` | `EE` | `Order Confirmation` | `EPIC-02` |

### 3.3 Process Input/Output Sufficiency Check (Grey Hole Prevention)

| Process ID | Process Name (Active Verb + Object) | Inbound Flows | Outbound Flows | Transformation Logic Summary |
| :--- | :--- | :--- | :--- | :--- |
| **P1.0** | `Authenticate Customer` | `DF-01, DF-07` | `DF-02, DF-08, DF-15` | Compares credentials to the stored hash, issues a session token, records the attempt. |
| **P2.0** | `Validate Order Request` | `DF-03, DF-08` | `DF-09, DF-10` | Checks the order for the authenticated customer, assigns an order ID, computes the amount due. |
| **P3.0** | `Process Order Payment` | `DF-06, DF-10` | `DF-05, DF-11, DF-13` | Requests the charge, records the authorization outcome, emits an audit event. |
| **P4.0** | `Issue Order Confirmation` | `DF-12` | `DF-04` | Builds the confirmation from the persisted order. |
| **P5.0** | `Record Audit Event` | `DF-13` | `DF-14` | Appends a log entry with a generated entry ID. |

---

## 4. Data Dictionary (Payload Specification)

| Flow ID | Payload Name | Data Attributes & Types | Mandatory/Optional | Sensitivity Label |
| :--- | :--- | :--- | :--- | :--- |
| **DF-01** | `Login Credentials` | `username (String), password (String)` | Mandatory | `$Credentials` |
| **DF-02** | `Session Token` | `session_token (String, generated), expires_at (ISO8601, generated)` | Mandatory | `$Credentials` |
| **DF-03** | `Order Request` | `items_list (Array), shipping_address (String), total_amount (Decimal), currency (String)` | Mandatory | `$Confidential, $PII` |
| **DF-04** | `Order Confirmation` | `order_id (String), status (Enum), timestamp (ISO8601)` | Mandatory | `$Internal` |
| **DF-05** | `Payment Charge Request` | `order_id (String), total_amount (Decimal), currency (String)` | Mandatory | `$Confidential` |
| **DF-06** | `Payment Authorization Result` | `order_id (String), auth_status (Enum), auth_reference (String)` | Mandatory | `$Confidential` |
| **DF-07** | `Stored Credential Hash` | `customer_id (String), password_hash (String)` | Mandatory | `$Credentials` |
| **DF-08** | `Authenticated Customer Identity` | `customer_id (String)` | Mandatory | `$PII` |
| **DF-09** | `Validated Order Record` | `order_id (String, generated), customer_id (String), items_list (Array), shipping_address (String), total_amount (Decimal), currency (String)` | Mandatory | `$Confidential, $PII` |
| **DF-10** | `Payment Due Summary` | `order_id (String, generated), total_amount (Decimal), currency (String)` | Mandatory | `$Confidential` |
| **DF-11** | `Payment Status Record` | `order_id (String), payment_status (Enum, derived), auth_reference (String)` | Mandatory | `$Confidential` |
| **DF-12** | `Stored Order Details` | `order_id (String), status (Enum), timestamp (ISO8601)` | Mandatory | `$Internal` |
| **DF-13** | `Audit Event` | `event_type (String, generated), order_id (String), auth_status (Enum), event_timestamp (ISO8601, generated)` | Mandatory | `$Internal` |
| **DF-14** | `Audit Log Entry` | `log_entry_id (String, generated), event_type (String), order_id (String), auth_status (Enum), event_timestamp (ISO8601)` | Mandatory | `$Internal` |
| **DF-15** | `Login Attempt Record` | `customer_id (String), attempt_timestamp (ISO8601, generated), attempt_result (Enum, generated)` | Mandatory | `$PII` |

---

## 5. Data Store Specification & CRUD Matrix

| Data Store ID | Store Name (Noun Phrase) | Conceptual Entities | CRUD by Process | Sensitivity Label | Encryption & Retention Policy |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **DS-01** | `Customer Account Records` | Accounts, Credential Hashes, Login Attempts | `P1.0 (R, U)` | `$PII, $Credentials` | AES-256 at rest; salted Argon2id password hashes `[ASSUMPTION]` |
| **DS-02** | `Order Repository` | Orders, Line Items, Payment Status | `P2.0 (C)`, `P3.0 (U)`, `P4.0 (R)` | `$Confidential, $PII` | AES-256 at rest `[ASSUMPTION]` |
| **DS-03** | `Audit Log` | Audit Entries | `P5.0 (C)` | `$Internal` | Append-only, 7-year retention `[ASSUMPTION]` |

---

## 6. Trust Boundaries & Security Profile (xDECAF & STRIDE)

### 6.1 xDECAF Security Invariants Verification

| Invariant | Applies to | Evidence |
| :--- | :--- | :--- |
| **Rule 1** - $PII / $Credentials never reach an unencrypted store | `DS-01`, `DS-02` | Section 5 states AES-256 at rest for both `[ASSUMPTION]`. |
| **Rule 2** - $Credentials never flow to an external entity unless tokenized | `DF-02` | Payload carries a generated session token, not the password. |

### 6.2 STRIDE Threat Matrix (Boundary-Crossing Flows)

| Boundary Flow | Trust Boundary Crossed | STRIDE Threat Category | Vulnerability Mechanism | Mitigation Control & Provenance |
| :--- | :--- | :--- | :--- | :--- |
| **DF-01** (`ACT-01 -> P1.0`) | `TB-01 -> TB-02` | **S, T, I, D, E** | Credential stuffing, sniffing, login flooding. | TLS 1.3, rate limiting, account lockout, schema validation `[ASSUMPTION]`. |
| **DF-02** (`P1.0 -> ACT-01`) | `TB-02 -> TB-01` | **T, I** | Session token theft or tampering in transit. | TLS 1.3, short-lived signed token `[ASSUMPTION]`. |
| **DF-03** (`ACT-01 -> P2.0`) | `TB-01 -> TB-02` | **S, T, I, D, E** | Forged or tampered order payload. | Session token check, TLS 1.3, schema validation, RBAC `[ASSUMPTION]`. |
| **DF-04** (`P4.0 -> ACT-01`) | `TB-02 -> TB-01` | **T, I** | Confirmation tampered or disclosed. | TLS 1.3 `[ASSUMPTION]`. |
| **DF-05** (`P3.0 -> ACT-02`) | `TB-02 -> TB-01` | **T, I** | Charge request tampering or disclosure. | mTLS to the gateway, HMAC signature `[ASSUMPTION]`. |
| **DF-06** (`ACT-02 -> P3.0`) | `TB-01 -> TB-02` | **S, T, I** | Forged authorization result. | Signed callback verification, mTLS `[ASSUMPTION]`. |
| **DF-07, DF-15** (`DS-01 <-> P1.0`) | `TB-03 <-> TB-02` | **T, I** | Unauthorized read/modification of credential data. | AES-256 at rest, service-account access control `[ASSUMPTION]`. |
| **DF-09, DF-11, DF-12** (`P2.0/P3.0/P4.0 <-> DS-02`) | `TB-02 <-> TB-03` | **T, I** | Order data disclosure or tampering at rest. | AES-256 at rest, parameterized queries `[ASSUMPTION]`. |
| **DF-14** (`P5.0 -> DS-03`) | `TB-02 -> TB-03` | **R, T** | Audit entries altered or deleted. | Append-only store, write-only service role `[ASSUMPTION]`. |

### 6.3 Assumption Register

| Ref | Assumption | Why it was needed |
| :--- | :--- | :--- |
| A-1 | TLS 1.3 on every boundary-crossing flow | URS names no transport security. |
| A-2 | AES-256 at rest for `DS-01`, `DS-02` | URS names no encryption standard. |

---

## 7. Bidirectional Requirements Traceability Matrix

| URS User Story ID | Epic ID | Actor ID | DFD Level 1 Process ID | Data Flows Involved | Data Stores Accessed |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **US-001** | `EPIC-01` | `ACT-01` | `P1.0` | `DF-01, DF-02, DF-07, DF-08, DF-15` | `DS-01` |
| **US-002** | `EPIC-02` | `ACT-01` | `P2.0` | `DF-03, DF-08, DF-09, DF-10` | `DS-02` |
| **US-003** | `EPIC-02` | `ACT-01` | `P4.0` | `DF-04, DF-12` | `DS-02` |
| **US-004** | `EPIC-03` | `ACT-01, ACT-02` | `P3.0` | `DF-05, DF-06, DF-10, DF-11, DF-13` | `DS-02` |
| **US-005** | `EPIC-04` | `ACT-01` | `P5.0` | `DF-13, DF-14` | `DS-03` |
