# Incident Notes: Q4 Peak Operations Postmortem

## Incident 1: Diwali Peak Carrier Congestion at FC-NORTH-DELHI
- **Date**: October 28, 2026
- **Impacted Orders**: 142 orders delayed in `packed` status; SLA breach rate spiked to 18%.
- **Root Cause**: Third-party carrier failed to dispatch 3 dedicated 32-foot trailers due to regional highway congestion and driver shortage.
- **Resolution**:
  - Activated backup logistics partner (Delhivery Air Cargo) for express parcels.
  - Rerouted new northern region customer orders to `FC-WEST-MUMBAI`.
- **Preventative Action**: Enacted dynamic carrier multi-allocation rule when hourly dispatch volume exceeds 1,000 units.

---

## Incident 2: Water Seepage in Warehouse Zone B (FC-WEST-MUMBAI)
- **Date**: November 14, 2026
- **Impacted Stock**: 24 units of `SKU-108` (Microfiber Cleaning Cloths) and 12 units of `SKU-120` (Green Tea Bags).
- **Root Cause**: Heavy unseasonal rain caused HVAC gutter overflow directly above `BIN-B3` and `BIN-B4`.
- **Resolution**:
  - Affected bins immediately quarantined.
  - 18 unsellable units written off to `damaged_qty` via ticket `TICK-2026-004`.
  - Roofing and drain lines sealed by facilities contractor.
- **Preventative Action**: Relocated moisture-sensitive paper and food products to elevated mezzanine racks (`Zone C`).

---

## Incident 3: Barcode Scan Mismatch on Apparel Fast-Picks
- **Date**: November 20, 2026
- **Impacted SKUs**: `SKU-114` (Fleece Hoodie Black M) vs `SKU-115` (Fleece Hoodie Black L).
- **Root Cause**: Supplier packaged size M with size L outer polybag barcode stickers.
- **Resolution**:
  - 5 customer complaints flagged via voice agent support tickets (`TICK-2026-008`, `TICK-2026-009`).
  - Total batch recall from bins `BIN-A3` and `BIN-A4` for manual relabeling.
- **Preventative Action**: Inbound dock now conducts a mandatory 5% random size-tag check against physical neck tags.
