# Carrier Delays & Return-to-Origin (RTO) SOP

## 1. Carrier Delays

### 1.1 Detection & Flagging
- Orders in `shipped` status are tracked via logistics API webhooks.
- If a carrier misses the scheduled pickup window by > 3 hours or a package remains scanless at an intermediate transit hub for > 48 hours, the order is flagged as `delayed`.

### 1.2 Mitigation Actions
- Priority notification sent to logistics partner account manager.
- If delay exceeds 72 hours, an automated prompt asks the customer whether they prefer reshipment from another fulfillment center or a refund.

## 2. Return-to-Origin (RTO)

### 2.1 Causes of RTO
- Customer unavailable after 3 delivery attempts.
- Incomplete or incorrect delivery address.
- Customer refusal at doorstep (COD or changed mind).

### 2.2 Inbound RTO Inspection Protocol
1. RTO packages arrive at the Reverse Logistics Bay.
2. Inbound operator scans tracking number and links to `order_number`.
3. Package is opened under CCTV surveillance and inspected:
   - **Intact & Unopened**: Product is returned to active stock (`transaction_type = 'return_restock'`).
   - **Damaged / Opened**: Routed to QC technician for damage logging (`transaction_type = 'damage_writeoff'`).
   - **Wrong Product Returned (Fraud)**: Flagged for investigation; security incident logged.
