# SLA Escalation Guidelines

## 1. Overview
Service Level Agreements (SLAs) guarantee timely processing and dispatch of all customer orders. This document outlines breach thresholds and escalation hierarchies.

## 2. Fulfillment SLA Standards
| Order Type | Max Time to Pack | Max Time to Dispatch | Total SLA Window |
| :--- | :--- | :--- | :--- |
| **Express / Prime** | 2 Hours | 2 Hours | **4 Hours** |
| **Standard** | 12 Hours | 12 Hours | **24 Hours** |
| **Heavy / Bulk Goods**| 24 Hours | 24 Hours | **48 Hours** |

## 3. SLA Alert Triggers
- **Amber Alert (SLA at 75% elapsed)**:
  - If a pending order reaches 3 hours (Express) or 18 hours (Standard) without being packed.
  - Action: Floor Lead is pinged on the dashboard; order prioritized at picking station.
- **Red Alert (SLA Breached / Overdue)**:
  - Elapsed time exceeds SLA deadline (`sla_deadline < CURRENT_TIMESTAMP`).
  - Action: Order marked as `delayed`. Escalated to Facility Operations Head.
  - Automated notification sent to customer offering revised delivery estimate.

## 4. Voice Agent Response Rules for Delayed Orders
When a customer or supervisor queries an order that is delayed:
1. Acknowledge current order status clearly.
2. State the fulfillment center location and current bottleneck reason (e.g., carrier delay, inventory replenishment).
3. Provide the revised estimated shipping timestamp.
4. Offer to create an urgent support ticket (`category = 'carrier_delay'` or `'pick_pack_error'`) if priority intervention is requested.
