# Stock Mismatch & Discrepancy Protocol

## 1. Problem Statement
A stock mismatch occurs when physical stock counted in a bin does not match the system's recorded `available_qty`.

## 2. Immediate Freeze Procedure
When an inventory discrepancy is detected by a picker or during a spot audit:
1. **Bin Freeze**: Mark the affected bin as **Temporarily Frozen** on HHT to prevent further automated order wave allocations.
2. **Cycle Count Request**: Trigger an immediate blind cycle count for that SKU across all bins in the fulfillment center.
3. **Reconciliation Steps**:
   - Check recent order item picks for the same SKU in the last 24 hours.
   - Inspect adjacent bins (`BIN-A1` vs `BIN-A2`) for misplaced stock.
   - Verify packing reject/rework stations.

## 3. Adjustment & Ledger Logging
- If items are found misplaced: Perform bin transfer to restore correct bin count.
- If physical count is permanently short:
  - Update `available_qty` to reflect true physical count.
  - Insert audit row into `inventory_ledger` with `transaction_type = 'stock_count'`, delta quantity, and reference reason.
  - Create support ticket under category `stock_mismatch` if variance exceeds 3 units or ₹1,500 value.
