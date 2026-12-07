# URS-SHOP-001: Shop Ordering Platform

## 1. Actors

| ID | Name | Description |
| :--- | :--- | :--- |
| **ACT-01** | `Customer` | A registered buyer using the web storefront |
| **ACT-02** | `Payment Gateway` | External card processor (third-party system) |

## 2. Functional Requirements

### **EPIC-01:** Customer Authentication

#### [US-001] Log in to my account
**As a** `Customer`, **I want to** `log in with my username and password`, so that I can place orders.
**Acceptance Criteria:**
- The system stores each login attempt with its result.
- A session token is returned on success.

### **EPIC-02:** Order Placement

#### [US-002] Place an order
**As a** `Customer`, **I want to** `submit an order with items and a shipping address`, so that goods are shipped.
**Acceptance Criteria:**
- The order is saved in the order repository with a unique order ID.

#### [US-003] See my order confirmation
**As a** `Customer`, **I want to** `receive an order confirmation`, so that I know the order was accepted.

### **EPIC-03:** Payment Processing

#### [US-004] Pay for my order
**As a** `Customer`, **I want to** `pay for my order by card`, so that it can be fulfilled.
**Acceptance Criteria:**
- The Payment Gateway authorizes the charge and returns a result.
- The payment status is stored with the order.

### **EPIC-04:** Audit and Compliance

#### [US-005] Have payment decisions audited
**As a** `Customer`, **I want to** `have every payment decision recorded in an audit log`, so that I can dispute charges.
