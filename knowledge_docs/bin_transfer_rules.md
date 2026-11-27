# Bin Transfer & Zone Rebalance Rules

## 1. Overview
Bin transfers involve moving inventory between bins within a fulfillment center (e.g., from bulk storage zone to forward-pick zone, or bin-to-bin rebalancing).

## 2. Permitted Transfer Triggers
- **Replenishment**: Forward-pick bin quantity drops below minimum threshold (under 5 units).
- **Consolidation**: Merging fragmented inventory of the same SKU across multiple bins into a single bin.
- **Zone Rebalancing**: Moving fast-moving SKUs closer to packing lanes (Zone A).
- **Quarantine Move**: Relocating suspected damaged or disputed stock to the quarantine bin (Zone Q).

## 3. Mandatory Transfer Protocol
1. **Source Bin Scan**: Scan the barcode of the source bin (e.g., `BIN-C2`).
2. **Item Verification**: Scan the product SKU barcode (e.g., `SKU-101`).
3. **Quantity Entry**: Enter the exact quantity being relocated.
4. **Target Bin Scan**: Scan the barcode of the target destination bin (e.g., `BIN-A1`).
5. **Confirmation**: Confirm transfer on HHT. The system creates a ledger entry recording the source, target, and user ID.

## 4. Strict Constraints
- **Zero Ghost Transfers**: Never physically move items without completing the HHT scan sequence. Physical moves without scan result in phantom shortages.
- **Max Bin Capacity**: Never exceed maximum bin capacity:
  - Small shelf bins (`BIN-A*`, `BIN-B*`): Maximum 50 units or 15 kg.
  - Pallet racks (`BIN-C*`, `BIN-D*`): Maximum 500 units or 500 kg.
- **Mixed SKU Policy**: Do not place high-velocity similar-looking SKUs in the same bin (e.g., black t-shirt M and black t-shirt L must have separate bins).
