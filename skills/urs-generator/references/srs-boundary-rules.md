# Scope boundary: URS (problem domain) vs SRS (solution domain)

A URS says what users must be able to do and observe. How the product is built belongs to the SRS or design documents. Solution details in a URS lock the team into choices nobody has analysed yet, and they make stories untestable by business users.

| Dimension | Belongs in a URS | Belongs in an SRS (never here) |
|---|---|---|
| Perspective | operational actors and business workflows | architecture, code layout, technology stack |
| Behaviour | what the actor can observe | algorithms, jobs, queues, memory handling |
| Data | business concepts ("Sales Invoice") | tables, columns, types, keys |
| Interfaces | what a person does ("uploads a receipt") | endpoints, payloads, status codes, ciphers |
| Actors | roles and external organisations | components, services, developer roles |

## What the linter enforces
`scripts/urs_lib.py` is the single source of truth (`SRS_HARD`, `SRS_SOFT`).

* **Error:** SQL and named databases, `API`, REST, GraphQL, gRPC, endpoint, webhook, JSON/XML payload, microservice, cron, Docker, Kubernetes, Kafka, UUID, primary or foreign key, table schema, Redux, Flutter, CSS, DOM, state management, HTTP status codes, `/api/...` paths, SSL/TLS.
* **Warning only** (also ordinary business words): query, controller, React, Vue, Angular, JSON, XML, boolean, database, server, backend, frontend, cache.

## Rewriting solution-shaped input
| The source says | Write instead |
|---|---|
| "Store receipts in an S3 bucket via REST API" | WHEN a Registered Buyer submits a payment proof, the Portal SHALL keep it available on the invoice for [TBD: retention period]. |
| "Cron job closes stale orders at midnight" | WHEN an order has had no payment for [TBD] days, the Portal SHALL set its status to "Expired". |
| "Return HTTP 404 if invoice missing" | IF the Registered Buyer opens an invoice number that does not exist, THEN the Portal SHALL show the message "Invoice not found". |
| "Dashboard queries PostgreSQL every 5 s" | WHILE the Finance Manager has the dashboard open, the Portal SHALL show payment counts no older than [TBD] seconds. |
| "As a developer I want an endpoint for ..." | Find the human or external system that needs the outcome and write the story for them. |

## When the mention is a genuine external constraint
A named legacy system the client mandates is a fact about the context, not a design choice. Keep it, but make the exception visible and reviewed:
`<!-- urs-lint: ignore SRS-LEAK -- client mandates integration with their existing PostgreSQL ERP -->`
The reason is mandatory and every waiver is printed in the validator report and in the hand-over. Waive only after the user confirms.
