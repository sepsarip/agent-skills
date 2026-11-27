---
project_name: "NusaTrade Distributor Portal"
version: "0.1"
date: "2026-11-27"
language: en
status: Draft
---
# User Requirements Specification: NusaTrade Distributor Portal

## 1. Introduction
### 1.1 Purpose
This URS records what Registered Buyers and the Finance Manager need to accomplish when they pay invoices through the Portal. It describes needs and externally observable behaviour only.

### 1.2 Scope
In scope: payment proof upload, status visibility and payment confirmation. Out of scope: product catalogue and shipping.

### 1.3 Definitions
| Term | Meaning |
|---|---|
| Portal | The NusaTrade Distributor Portal |
| Payment Proof | A bank transfer receipt supplied as a PDF, JPG or PNG file |

## 2. General Description
### 2.1 Actors
| Actor | Type | Description |
|---|---|---|
| Registered Buyer | Human | Distributor employee with an approved NusaTrade account who pays invoices |
| Finance Manager | Human | NusaTrade employee who confirms incoming payments |

### 2.2 Operating Context
Buyers work from offices across Indonesia on desktop and mobile browsers. Payments arrive by bank transfer.

### 2.3 Evidence Base
E-001 stakeholder interview notes, E-002 current payment process memo, E-003 service agreement excerpt.

## 3. User Requirements Specification
### 3.1 Payment proof submission
#### [US-001] Upload payment proof
**As a** Registered Buyer, **I want to** upload a payment proof for an unpaid invoice, **so that** NusaTrade can confirm my payment.

- **EARS:** WHEN a Registered Buyer submits a payment proof for an unpaid invoice, the Portal SHALL attach the payment proof to the invoice and set the invoice status to "Awaiting Confirmation".
- **Provenance:** [A2: Verified Source]
- **Source:** E-001, E-002
- **Acceptance Criteria:**
  - **AC-001.1** [Happy] Given an invoice with status "Unpaid", When the Registered Buyer uploads a 2 MB PDF payment proof, Then the Portal sets the invoice status to "Awaiting Confirmation" and lists the file name on the invoice.
  - **AC-001.2** [Negative] Given an invoice with status "Unpaid", When the Registered Buyer uploads an .exe file, Then the Portal rejects the upload and shows the message "Only PDF, JPG or PNG files are accepted".
  - **AC-001.3** [Boundary] Given an invoice with status "Unpaid", When the Registered Buyer uploads a payment proof of exactly 5 MB, Then the Portal accepts the upload.
  - **AC-001.4** [Boundary]
    ```gherkin
    Given an invoice with status "Unpaid"
    When the Registered Buyer uploads a payment proof of 5.1 MB
    Then the Portal rejects the upload
    And the Portal shows the message "File exceeds 5 MB"
    ```
  - **AC-001.5** [State] Given an invoice with status "Paid", When the Registered Buyer opens the invoice, Then the Portal hides the upload button.

#### [US-002] View confirmation status
**As a** Registered Buyer, **I want to** view the confirmation status of my payment proof, **so that** I know whether I must pay again.

- **EARS:** WHILE an invoice has the status "Awaiting Confirmation", the Portal SHALL display the date and time of the payment proof submission on the invoice.
- **Provenance:** [A1: Inferred Domain Rule]
- **Rationale:** In standard invoice workflows a buyer expects a visible outcome after submitting proof.
- **Acceptance Criteria:**
  - **AC-002.1** [Happy] Given an invoice with status "Awaiting Confirmation", When the Registered Buyer opens the invoice, Then the Portal displays the submission date and time.
  - **AC-002.2** [Negative] Given an invoice that the Finance Manager rejected, When the Registered Buyer opens the invoice, Then the Portal displays the rejection reason.
  - **AC-002.3** [State] Given an invoice with status "Awaiting Confirmation", When the Finance Manager confirms the payment proof, Then the Portal changes the invoice status to "Paid".

### 3.2 Payment confirmation
#### [US-003] Confirm payment proof
**As a** Finance Manager, **I want to** confirm a payment proof against the bank statement, **so that** the invoice is closed correctly.

- **EARS:** WHEN the Finance Manager confirms a payment proof, the Portal SHALL set the invoice status to "Paid" within [TBD: Requires Numerical Confirmation] seconds.
- **Provenance:** [A0: Candidate Observation]
- **Acceptance Criteria:**
  - **AC-003.1** [Happy] Given an invoice with status "Awaiting Confirmation", When the Finance Manager confirms the payment proof, Then the Portal sets the invoice status to "Paid".
  - **AC-003.2** [Negative] Given an invoice with status "Awaiting Confirmation", When the Finance Manager rejects the payment proof without entering a reason, Then the Portal keeps the status and asks the Finance Manager for a reason.
  - **AC-003.3** [Boundary] Given an invoice with status "Awaiting Confirmation", When the Finance Manager confirms the payment proof, Then the Portal sets the status "Paid" within [TBD: Requires Numerical Confirmation] seconds.

## 4. User-Centric Non-Functional Requirements
#### [NFR-001] Upload completion time
- **EARS:** The Portal SHALL complete the upload of a 5 MB payment proof within [TBD: Requires Numerical Confirmation] seconds on a 4G mobile connection.
- **Provenance:** [A0: Candidate Observation]

#### [NFR-002] Availability for buyers
- **EARS:** The Portal SHALL be available to Registered Buyers for 99.5% of each calendar month between 06:00 and 22:00 WIB.
- **Provenance:** [A2: Verified Source]
- **Source:** E-003

## 5. Requirements Traceability Matrix
| Req ID | Actor | Provenance | Evidence or rationale |
|---|---|---|---|
| US-001 | Registered Buyer | A2 | E-001, E-002 |
| US-002 | Registered Buyer | A1 | Standard invoice workflow |
| US-003 | Finance Manager | A0 | Needs confirmation of the time limit |
| NFR-001 | Registered Buyer | A0 | Needs confirmation of the time limit |
| NFR-002 | Registered Buyer | A2 | E-003 |
