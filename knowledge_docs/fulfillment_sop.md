# Fulfillment Standard Operating Procedure (SOP)

## 1. Purpose & Scope
This SOP defines the end-to-end warehouse workflow for processing customer orders across all regional fulfillment centers (`FC-NORTH-DELHI`, `FC-WEST-MUMBAI`, `FC-SOUTH-BLR`).

## 2. Process Stages

### 2.1 Order Ingestion & Wave Batching
- New customer orders in `pending` status are ingested into the Warehouse Management System (WMS).
- Orders are batched into picking waves every 15 minutes based on delivery zone, carrier pickup slot, and bin proximity.

### 2.2 Picking
1. Pickers receive digital pick-lists on their Handheld Terminal (HHT).
2. The HHT guides the picker via the optimal bin path (e.g., `BIN-A1` -> `BIN-A4` -> `BIN-B2`).
3. **Mandatory Scan**: Picker must scan the bin barcode first, then scan the product SKU barcode.
4. If a SKU barcode does not match or the bin is empty, the picker must trigger an immediate **Stock Mismatch Flag** on the HHT and proceed to the backup pick location.

### 2.3 Packing & Quality Check (QC)
1. Items arrive at the packing station in totes.
2. The packer scans the tote barcode to display the order manifest on the terminal.
3. Every item is visually inspected for defects, leaks, or seal tampering.
4. Fragile items (electronics, glassware) must be wrapped in dual-layer bubble wrap and placed in corrugated boxes with bubble dunnage.
5. Apparel and soft goods must be placed in tamper-evident polybags.
6. The packer scans the packing slip and prints the shipping label.
7. Order status is updated from `pending` to `packed`.

### 2.4 Staging & Dispatch
- Packed cartons are moved to the outbound staging bay designated for the assigned carrier (e.g., BlueDart, Delhivery, Ecom Express).
- Upon carrier handover, manifests are digitally scanned, and order status transitions to `shipped`.

## 3. SLA Deadlines
- **Express Orders**: Must be picked, packed, and staged within **4 hours** of order creation.
- **Standard Orders**: Must be dispatched within **24 hours** of order creation.
