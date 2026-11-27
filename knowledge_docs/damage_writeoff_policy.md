# Damage Write-Off & Scrap Policy

## 1. Policy Purpose
To establish clear, auditable guidelines for identifying, logging, isolating, and writing off damaged, expired, or unsellable stock from `available_qty`.

## 2. Damage Categorization
- **Grade 1 (Minor Outer Packaging Damage)**: The product is intact, but retail packaging is scuffed or creased. Action: Route to refurbished/outlet channel or repackage if seal intact.
- **Grade 2 (Functional or Cosmetic Defect)**: Cracked casing, liquid leak, broken glass, or expired FMCG batch. Action: Immediate damage write-off.
- **Grade 3 (Transit/Handling Catastrophe)**: Crushed pallet, severe water damage, or contaminated chemical spill. Action: Quarantine entire batch, file carrier insurance claim.

## 3. Write-off Procedure
1. **Isolation**: Move affected units immediately from active bins to the Quarantine Bin (`BIN-DMG-01`).
2. **Photo Documentation**: Take 2 clear photos of the damaged unit showing the barcode and defect.
3. **Supervisor Approval**:
   - Write-offs under ₹2,000 / $25: Warehouse Shift Lead approval.
   - Write-offs between ₹2,000 and ₹25,000: Operations Manager approval.
   - Write-offs over ₹25,000: Regional Supply Chain Director approval.
4. **Database Execution**:
   - Decrement `available_qty` from `inventory_stock`.
   - Increment `damaged_qty`.
   - Insert an `inventory_ledger` entry with `transaction_type = 'damage_writeoff'`, linking ticket or incident ID.
5. **Disposal**: Authorized weekly destruction or return-to-vendor (RTV).
