"""
CLI test script for all eCommerce voice agent tools.

Tests:
  1. RAG: search_knowledge_base
  2. READ: check_inventory, get_order_status
  3. WRITE: record_inventory_movement (success + rollback on negative stock)
  4. WRITE: create_support_ticket

Usage:
    python backend/test_tools_cli.py
"""

import sys
import json
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from backend.tools import (
    search_knowledge_base,
    check_inventory,
    get_order_status,
    record_inventory_movement,
    create_support_ticket,
    execute_tool,
)
from backend.db import close_pool


def pp(label: str, result: dict):
    """Pretty-print a tool result."""
    print(f"\n{'='*70}")
    print(f"  TEST: {label}")
    print(f"{'='*70}")
    print(json.dumps(result, indent=2, default=str))
    status = result.get("status", "")
    icon = "✔" if status == "success" else ("⚠" if status == "no_results" else "✘")
    print(f"  → Result: {icon} {status}")


def run_all_tests() -> int:
    print("\n" + "=" * 70)
    print("  eCommerce Voice Agent — Tool Verification Suite")
    print("=" * 70)
    passed = 0
    failed = 0

    # ---- 1. RAG: Knowledge Base Search ----
    try:
        r = search_knowledge_base("What is the SLA deadline for express orders?")
        pp("RAG: Search for SLA deadline", r)
        assert r["status"] in ("success", "no_results"), f"Unexpected status: {r['status']}"
        if r["status"] == "success":
            assert len(r["results"]) > 0, "Expected at least one result"
            print(f"  → Found {r['result_count']} relevant doc sections")
        passed += 1
    except Exception as e:
        print(f"\n❌ RAG TEST FAILED: {e}")
        failed += 1

    try:
        r = search_knowledge_base("damage write-off procedure quarantine bin")
        pp("RAG: Search for damage write-off", r)
        assert r["status"] == "success"
        passed += 1
    except Exception as e:
        print(f"\n❌ RAG TEST 2 FAILED: {e}")
        failed += 1

    # ---- 2. READ: Inventory Check ----
    try:
        r = check_inventory("SKU-101")
        pp("INVENTORY: Check SKU-101 (all FCs)", r)
        assert r["status"] == "success"
        assert r["product"]["sku"] == "SKU-101"
        assert len(r["stock_locations"]) > 0
        print(f"  → Total available: {r['summary']['total_available']} across {r['summary']['locations_count']} locations")
        if r["low_stock_alerts"]:
            print(f"  → ⚠ LOW STOCK ALERTS: {len(r['low_stock_alerts'])}")
        passed += 1
    except Exception as e:
        print(f"\n❌ INVENTORY TEST FAILED: {e}")
        failed += 1

    try:
        r = check_inventory("SKU-120", fulfillment_center="FC-WEST-MUMBAI")
        pp("INVENTORY: Check SKU-120 at FC-WEST-MUMBAI (critical low stock)", r)
        assert r["status"] == "success"
        assert len(r["low_stock_alerts"]) > 0, "Expected low stock alert for SKU-120"
        passed += 1
    except Exception as e:
        print(f"\n❌ INVENTORY TEST 2 FAILED: {e}")
        failed += 1

    try:
        r = check_inventory("SKU-999")
        pp("INVENTORY: Check non-existent SKU-999", r)
        assert r["status"] == "not_found"
        passed += 1
    except Exception as e:
        print(f"\n❌ INVENTORY NOT-FOUND TEST FAILED: {e}")
        failed += 1

    # ---- 3. READ: Order Status ----
    try:
        r = get_order_status("ORD-2026-1017")
        pp("ORDER: Status of delayed order ORD-2026-1017", r)
        assert r["status"] == "success"
        assert r["order"]["status"] == "delayed"
        assert r["sla_status"] == "BREACHED"
        assert len(r["items"]) > 0
        print(f"  → SLA: {r['sla_status']}, Items: {len(r['items'])}, Linked tickets: {len(r['linked_tickets'])}")
        passed += 1
    except Exception as e:
        print(f"\n❌ ORDER TEST FAILED: {e}")
        failed += 1

    try:
        r = get_order_status("ORD-2026-1001")
        pp("ORDER: Status of pending order ORD-2026-1001", r)
        assert r["status"] == "success"
        assert r["order"]["status"] == "pending"
        passed += 1
    except Exception as e:
        print(f"\n❌ ORDER TEST 2 FAILED: {e}")
        failed += 1

    # ---- 4. WRITE: Inventory Movement ----
    # 4a. Valid restock
    try:
        r = record_inventory_movement(
            sku="SKU-101",
            fulfillment_center="FC-NORTH-DELHI",
            delta_qty=5,
            reason="restock",
            reference_id="TEST-RESTOCK-001",
            notes="CLI test: adding 5 units",
        )
        pp("WRITE: Restock SKU-101 at FC-NORTH-DELHI (+5)", r)
        assert r["status"] == "success"
        assert r["details"]["delta"] == 5
        assert r["details"]["new_available"] == r["details"]["previous_available"] + 5
        passed += 1
    except Exception as e:
        print(f"\n❌ RESTOCK TEST FAILED: {e}")
        failed += 1

    # 4b. Reverse it back
    try:
        r = record_inventory_movement(
            sku="SKU-101",
            fulfillment_center="FC-NORTH-DELHI",
            delta_qty=-5,
            reason="stock_count",
            reference_id="TEST-REVERSE-001",
            notes="CLI test: reversing test restock",
        )
        pp("WRITE: Reverse stock adjustment SKU-101 (-5)", r)
        assert r["status"] == "success"
        passed += 1
    except Exception as e:
        print(f"\n❌ REVERSE TEST FAILED: {e}")
        failed += 1

    # 4c. Invalid: should fail with negative stock
    try:
        r = record_inventory_movement(
            sku="SKU-120",
            fulfillment_center="FC-WEST-MUMBAI",
            delta_qty=-999,
            reason="damage_writeoff",
            notes="CLI test: should fail (negative stock)",
        )
        pp("WRITE: Invalid negative stock test SKU-120 (-999)", r)
        assert r["status"] == "error"
        assert "negative" in r["message"].lower()
        print("  → Correctly rejected negative stock!")
        passed += 1
    except Exception as e:
        print(f"\n❌ NEGATIVE STOCK REJECTION TEST FAILED: {e}")
        failed += 1

    # 4d. Invalid reason
    try:
        r = record_inventory_movement(
            sku="SKU-101",
            fulfillment_center="FC-NORTH-DELHI",
            delta_qty=1,
            reason="invalid_reason",
        )
        pp("WRITE: Invalid reason test", r)
        assert r["status"] == "error"
        passed += 1
    except Exception as e:
        print(f"\n❌ INVALID REASON TEST FAILED: {e}")
        failed += 1

    # ---- 5. WRITE: Support Ticket ----
    try:
        r = create_support_ticket(
            title="CLI test: bin count discrepancy in Zone B",
            category="stock_mismatch",
            priority="high",
            sku="SKU-105",
            description="Automated test ticket from test_tools_cli.py. Safe to delete.",
        )
        pp("WRITE: Create support ticket (stock_mismatch)", r)
        assert r["status"] == "success"
        assert r["ticket"]["category"] == "stock_mismatch"
        assert r["ticket"]["priority"] == "high"
        print(f"  → Created ticket: {r['ticket']['ticket_number']}")
        passed += 1
    except Exception as e:
        print(f"\n❌ SUPPORT TICKET TEST FAILED: {e}")
        failed += 1

    # ---- 6. Tool Dispatcher ----
    try:
        r = execute_tool("check_inventory", {"sku": "SKU-102"})
        pp("DISPATCHER: execute_tool('check_inventory', {'sku': 'SKU-102'})", r)
        assert r["status"] == "success"
        passed += 1
    except Exception as e:
        print(f"\n❌ DISPATCHER TEST FAILED: {e}")
        failed += 1

    try:
        r = execute_tool("unknown_function", {})
        pp("DISPATCHER: execute_tool('unknown_function', {})", r)
        assert r["status"] == "error"
        passed += 1
    except Exception as e:
        print(f"\n❌ UNKNOWN TOOL TEST FAILED: {e}")
        failed += 1

    # ---- Summary ----
    print("\n" + "=" * 70)
    total = passed + failed
    if failed == 0:
        print(f"  🎉 ALL {total} TESTS PASSED!")
    else:
        print(f"  ⚠ {passed}/{total} tests passed, {failed} FAILED")
    print("=" * 70)

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    try:
        sys.exit(run_all_tests())
    finally:
        close_pool()
