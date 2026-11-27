"""
Database action tools and Gemini function declarations for the eCommerce voice agent.

Each tool function:
- Uses backend.db context managers for connection pooling & auto-commit/rollback.
- Returns plain dicts/lists serializable to JSON for Gemini tool responses.
- Validates inputs before touching the database.

Also exports TOOL_DECLARATIONS (list of google.genai types.Tool) for the Gemini Live session config.
"""

import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from backend.db import get_db_connection, get_db_cursor
from backend.rag import search_knowledge_base as _rag_search


# ============================================================================
# 1. search_knowledge_base
# ============================================================================

def search_knowledge_base(query: str, top_k: int = 3) -> Dict[str, Any]:
    """
    Searches the knowledge_docs Markdown files and returns relevant excerpts
    with file names, section headings, and relevance scores for source citations.
    """
    t0 = time.time()
    results = _rag_search(query, top_k=top_k)
    elapsed_ms = round((time.time() - t0) * 1000, 1)

    if not results:
        return {
            "status": "no_results",
            "message": f"No relevant knowledge base articles found for query: '{query}'",
            "query": query,
            "search_time_ms": elapsed_ms,
        }

    formatted = []
    for r in results:
        # Truncate long content for voice-friendly summaries
        content_excerpt = r["content"][:800]
        if len(r["content"]) > 800:
            content_excerpt += "..."
        formatted.append({
            "source_file": r["file"],
            "document_title": r["title"],
            "section_heading": r["section"],
            "relevance_score": r["score"],
            "excerpt": content_excerpt,
        })

    return {
        "status": "success",
        "query": query,
        "result_count": len(formatted),
        "search_time_ms": elapsed_ms,
        "results": formatted,
    }


# ============================================================================
# 2. check_inventory
# ============================================================================

def check_inventory(sku: str, fulfillment_center: Optional[str] = None) -> Dict[str, Any]:
    """
    Queries products and inventory_stock for a given SKU.
    Returns product details, stock levels across fulfillment centers,
    reorder threshold, and low-stock alerts.
    """
    t0 = time.time()
    sku = sku.strip().upper()

    with get_db_cursor(commit_on_success=False, dict_cursor=True) as cur:
        # Fetch product master info
        cur.execute(
            "SELECT id, sku, name, category, unit_price, cost_price, reorder_threshold, is_active "
            "FROM products WHERE sku = %s;",
            (sku,),
        )
        product = cur.fetchone()

        if not product:
            return {
                "status": "not_found",
                "message": f"No product found with SKU '{sku}'. Please verify the SKU code.",
                "sku": sku,
            }

        product = dict(product)
        product["unit_price"] = float(product["unit_price"])
        product["cost_price"] = float(product["cost_price"])

        # Fetch stock across fulfillment centers
        stock_query = """
            SELECT fulfillment_center, zone, bin_id, available_qty, reserved_qty, damaged_qty
            FROM inventory_stock
            WHERE sku = %s
        """
        params: list = [sku]
        if fulfillment_center:
            stock_query += " AND fulfillment_center = %s"
            params.append(fulfillment_center.strip())

        stock_query += " ORDER BY fulfillment_center, bin_id;"
        cur.execute(stock_query, params)
        stock_rows = cur.fetchall()

        stock_entries = []
        total_available = 0
        total_reserved = 0
        total_damaged = 0
        low_stock_alerts = []

        for row in stock_rows:
            row = dict(row)
            total_available += row["available_qty"]
            total_reserved += row["reserved_qty"]
            total_damaged += row["damaged_qty"]

            reorder_threshold = product["reorder_threshold"]
            if row["available_qty"] <= reorder_threshold:
                severity = "CRITICAL" if row["available_qty"] < (reorder_threshold / 2) else "WARNING"
                low_stock_alerts.append({
                    "fulfillment_center": row["fulfillment_center"],
                    "bin_id": row["bin_id"],
                    "available_qty": row["available_qty"],
                    "reorder_threshold": reorder_threshold,
                    "severity": severity,
                })

            stock_entries.append(row)

    elapsed_ms = round((time.time() - t0) * 1000, 1)

    return {
        "status": "success",
        "product": product,
        "stock_locations": stock_entries,
        "summary": {
            "total_available": total_available,
            "total_reserved": total_reserved,
            "total_damaged": total_damaged,
            "locations_count": len(stock_entries),
        },
        "low_stock_alerts": low_stock_alerts,
        "query_time_ms": elapsed_ms,
    }


# ============================================================================
# 3. get_order_status
# ============================================================================

def get_order_status(order_id: str) -> Dict[str, Any]:
    """
    Queries orders, order_items, and linked support tickets for an order.
    Accepts order_number (e.g., 'ORD-2026-1017') or numeric ID.
    """
    t0 = time.time()
    order_id = order_id.strip()

    with get_db_cursor(commit_on_success=False, dict_cursor=True) as cur:
        # Try matching by order_number first, then by numeric id
        if order_id.upper().startswith("ORD"):
            cur.execute("SELECT * FROM orders WHERE order_number = %s;", (order_id.upper(),))
        else:
            try:
                numeric_id = int(order_id)
                cur.execute("SELECT * FROM orders WHERE id = %s;", (numeric_id,))
            except ValueError:
                cur.execute("SELECT * FROM orders WHERE order_number ILIKE %s;", (f"%{order_id}%",))

        order = cur.fetchone()
        if not order:
            return {
                "status": "not_found",
                "message": f"No order found matching '{order_id}'. Please check the order number.",
                "order_id": order_id,
            }

        order = dict(order)
        # Convert decimals and timestamps for JSON serialization
        order["total_amount"] = float(order["total_amount"])
        for ts_key in ("created_at", "sla_deadline", "shipped_at", "delivered_at", "updated_at"):
            if order.get(ts_key):
                order[ts_key] = order[ts_key].isoformat()

        # SLA status analysis
        now = datetime.now(timezone.utc)
        sla_deadline_raw = order.get("sla_deadline")
        sla_status = "unknown"
        if sla_deadline_raw:
            try:
                sla_dt = datetime.fromisoformat(sla_deadline_raw)
                if order["status"] in ("delivered", "cancelled"):
                    sla_status = "completed"
                elif sla_dt < now:
                    sla_status = "BREACHED"
                elif (sla_dt - now).total_seconds() < 3600:
                    sla_status = "AT_RISK"
                else:
                    sla_status = "on_track"
            except (ValueError, TypeError):
                sla_status = "unknown"

        # Fetch order items
        cur.execute(
            """
            SELECT oi.sku, p.name AS product_name, oi.quantity, oi.unit_price, oi.subtotal
            FROM order_items oi
            JOIN products p ON oi.product_id = p.id
            WHERE oi.order_id = %s
            ORDER BY oi.id;
            """,
            (order["id"],),
        )
        items = [dict(row) for row in cur.fetchall()]
        for item in items:
            item["unit_price"] = float(item["unit_price"])
            item["subtotal"] = float(item["subtotal"])

        # Fetch linked support tickets
        cur.execute(
            """
            SELECT ticket_number, category, priority, status, issue_summary, created_at
            FROM support_tickets
            WHERE order_id = %s
            ORDER BY created_at DESC;
            """,
            (order["id"],),
        )
        tickets = []
        for row in cur.fetchall():
            t = dict(row)
            if t.get("created_at"):
                t["created_at"] = t["created_at"].isoformat()
            tickets.append(t)

    elapsed_ms = round((time.time() - t0) * 1000, 1)

    return {
        "status": "success",
        "order": order,
        "sla_status": sla_status,
        "items": items,
        "linked_tickets": tickets,
        "query_time_ms": elapsed_ms,
    }


# ============================================================================
# 4. record_inventory_movement
# ============================================================================

VALID_MOVEMENT_REASONS = (
    "restock", "reservation", "damage_writeoff", "stock_count", "order_pack", "return_restock"
)


def record_inventory_movement(
    sku: str,
    fulfillment_center: str,
    delta_qty: int,
    reason: str,
    reference_id: Optional[str] = None,
    notes: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Validates non-negative resulting stock, updates inventory_stock,
    and inserts an audit entry into inventory_ledger inside a single transaction.

    - delta_qty: positive for inbound (restock), negative for outbound (writeoff).
    - reason: one of VALID_MOVEMENT_REASONS.
    """
    t0 = time.time()
    sku = sku.strip().upper()
    fulfillment_center = fulfillment_center.strip()
    reason = reason.strip().lower()

    # Validate reason
    if reason not in VALID_MOVEMENT_REASONS:
        return {
            "status": "error",
            "message": f"Invalid reason '{reason}'. Must be one of: {', '.join(VALID_MOVEMENT_REASONS)}",
        }

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            # Look up product
            cur.execute("SELECT id FROM products WHERE sku = %s;", (sku,))
            product_row = cur.fetchone()
            if not product_row:
                return {
                    "status": "error",
                    "message": f"Product with SKU '{sku}' not found.",
                }
            product_id = product_row[0]

            # Find first matching stock row for this SKU + FC
            cur.execute(
                """
                SELECT id, bin_id, available_qty, reserved_qty, damaged_qty
                FROM inventory_stock
                WHERE product_id = %s AND fulfillment_center = %s
                ORDER BY id
                LIMIT 1;
                """,
                (product_id, fulfillment_center),
            )
            stock_row = cur.fetchone()
            if not stock_row:
                return {
                    "status": "error",
                    "message": f"No stock record for SKU '{sku}' at '{fulfillment_center}'.",
                }

            stock_id, bin_id, current_avail, current_reserved, current_damaged = stock_row
            new_available = current_avail + delta_qty

            # Validate non-negative
            if new_available < 0:
                return {
                    "status": "error",
                    "message": (
                        f"Cannot apply delta of {delta_qty} to SKU '{sku}' at '{fulfillment_center}'. "
                        f"Current available: {current_avail}, resulting: {new_available} (would go negative)."
                    ),
                    "current_available": current_avail,
                    "requested_delta": delta_qty,
                }

            # Update stock
            if reason == "damage_writeoff":
                cur.execute(
                    """
                    UPDATE inventory_stock
                    SET available_qty = %s, damaged_qty = damaged_qty + %s, updated_at = CURRENT_TIMESTAMP
                    WHERE id = %s;
                    """,
                    (new_available, abs(delta_qty), stock_id),
                )
            else:
                cur.execute(
                    "UPDATE inventory_stock SET available_qty = %s, updated_at = CURRENT_TIMESTAMP WHERE id = %s;",
                    (new_available, stock_id),
                )

            # Insert ledger audit entry
            cur.execute(
                """
                INSERT INTO inventory_ledger
                    (product_id, sku, fulfillment_center, bin_id, transaction_type, quantity_change, balance_after, reference_id, notes)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id, created_at;
                """,
                (product_id, sku, fulfillment_center, bin_id, reason, delta_qty, new_available, reference_id, notes),
            )
            ledger_row = cur.fetchone()
            ledger_id = ledger_row[0]
            ledger_ts = ledger_row[1].isoformat() if ledger_row[1] else None

    elapsed_ms = round((time.time() - t0) * 1000, 1)

    return {
        "status": "success",
        "message": f"Inventory movement recorded successfully for {sku} at {fulfillment_center}.",
        "details": {
            "sku": sku,
            "fulfillment_center": fulfillment_center,
            "bin_id": bin_id,
            "previous_available": current_avail,
            "delta": delta_qty,
            "new_available": new_available,
            "reason": reason,
            "reference_id": reference_id,
            "ledger_entry_id": ledger_id,
            "ledger_timestamp": ledger_ts,
        },
        "execution_time_ms": elapsed_ms,
    }


# ============================================================================
# 5. create_support_ticket
# ============================================================================

VALID_TICKET_CATEGORIES = (
    "damaged_item", "stock_mismatch", "carrier_delay", "pick_pack_error", "general_query"
)
VALID_TICKET_PRIORITIES = ("low", "medium", "high", "urgent")


def create_support_ticket(
    title: str,
    category: str,
    priority: str = "medium",
    order_id: Optional[str] = None,
    sku: Optional[str] = None,
    description: str = "",
) -> Dict[str, Any]:
    """
    Creates a new support ticket. Auto-generates ticket number.
    Links to order and product if provided.
    """
    t0 = time.time()
    category = category.strip().lower()
    priority = priority.strip().lower()

    if category not in VALID_TICKET_CATEGORIES:
        return {
            "status": "error",
            "message": f"Invalid category '{category}'. Must be one of: {', '.join(VALID_TICKET_CATEGORIES)}",
        }
    if priority not in VALID_TICKET_PRIORITIES:
        return {
            "status": "error",
            "message": f"Invalid priority '{priority}'. Must be one of: {', '.join(VALID_TICKET_PRIORITIES)}",
        }

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            # Generate ticket number
            cur.execute("SELECT COUNT(*) FROM support_tickets;")
            ticket_count = cur.fetchone()[0]
            ticket_number = f"TICK-2026-{ticket_count + 100:03d}"

            # Resolve order ID if provided
            resolved_order_id = None
            fc = None
            if order_id:
                order_id = order_id.strip()
                if order_id.upper().startswith("ORD"):
                    cur.execute(
                        "SELECT id, fulfillment_center FROM orders WHERE order_number = %s;",
                        (order_id.upper(),),
                    )
                else:
                    try:
                        cur.execute(
                            "SELECT id, fulfillment_center FROM orders WHERE id = %s;",
                            (int(order_id),),
                        )
                    except ValueError:
                        pass
                order_row = cur.fetchone()
                if order_row:
                    resolved_order_id = order_row[0]
                    fc = order_row[1]

            # Resolve product ID if SKU provided
            resolved_product_id = None
            if sku:
                sku = sku.strip().upper()
                cur.execute("SELECT id FROM products WHERE sku = %s;", (sku,))
                prod_row = cur.fetchone()
                if prod_row:
                    resolved_product_id = prod_row[0]

            cur.execute(
                """
                INSERT INTO support_tickets
                    (ticket_number, order_id, product_id, sku, fulfillment_center,
                     category, priority, status, issue_summary, description,
                     reported_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s, 'open', %s, %s, 'Voice Agent')
                RETURNING id, ticket_number, status, created_at;
                """,
                (
                    ticket_number, resolved_order_id, resolved_product_id,
                    sku, fc, category, priority, title, description,
                ),
            )
            result = cur.fetchone()
            ticket_id, t_num, t_status, t_created = result

    elapsed_ms = round((time.time() - t0) * 1000, 1)

    return {
        "status": "success",
        "message": f"Support ticket {t_num} created successfully.",
        "ticket": {
            "id": ticket_id,
            "ticket_number": t_num,
            "issue_summary": title,
            "category": category,
            "priority": priority,
            "status": t_status,
            "order_id": order_id,
            "sku": sku,
            "created_at": t_created.isoformat() if t_created else None,
        },
        "execution_time_ms": elapsed_ms,
    }


# ============================================================================
# 6. Tool Dispatcher (for Gemini Live function call handling)
# ============================================================================

TOOL_REGISTRY = {
    "search_knowledge_base": search_knowledge_base,
    "check_inventory": check_inventory,
    "get_order_status": get_order_status,
    "record_inventory_movement": record_inventory_movement,
    "create_support_ticket": create_support_ticket,
}


def execute_tool(function_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    """
    Central dispatcher: looks up function_name in TOOL_REGISTRY and calls it.
    Returns the result dict or an error dict if the tool is unknown.
    """
    fn = TOOL_REGISTRY.get(function_name)
    if fn is None:
        return {"status": "error", "message": f"Unknown tool function: '{function_name}'"}

    try:
        return fn(**arguments)
    except Exception as e:
        return {"status": "error", "message": f"Tool execution error: {type(e).__name__}: {str(e)}"}


# ============================================================================
# 7. Gemini Tool Declarations (google.genai types)
# ============================================================================

def get_gemini_tool_declarations():
    """
    Returns a list of google.genai types.Tool objects for the Gemini Live session config.
    Import is deferred to avoid hard dependency during CLI testing.
    """
    from google.genai import types

    tools = [
        types.Tool(function_declarations=[
            types.FunctionDeclaration(
                name="search_knowledge_base",
                description=(
                    "Search the warehouse and fulfillment knowledge base (SOP documents, incident notes, "
                    "bin transfer rules, damage write-off policies, SLA escalation guidelines) for relevant "
                    "information. Use this when the user asks about warehouse procedures, policies, incident history, "
                    "or operational rules."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "query": types.Schema(
                            type=types.Type.STRING,
                            description="Natural language search query about warehouse operations, SOPs, or incidents.",
                        ),
                    },
                    required=["query"],
                ),
            ),
            types.FunctionDeclaration(
                name="check_inventory",
                description=(
                    "Check the current inventory stock level for a product SKU across fulfillment centers. "
                    "Returns available quantity, reserved quantity, damaged quantity, bin locations, "
                    "reorder threshold, and any low-stock alerts. SKU format: SKU-101 through SKU-130."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "sku": types.Schema(
                            type=types.Type.STRING,
                            description="Product SKU code (e.g., 'SKU-101', 'SKU-127').",
                        ),
                        "fulfillment_center": types.Schema(
                            type=types.Type.STRING,
                            description="Optional: Filter by fulfillment center (e.g., 'FC-NORTH-DELHI', 'FC-WEST-MUMBAI', 'FC-SOUTH-BLR').",
                        ),
                    },
                    required=["sku"],
                ),
            ),
            types.FunctionDeclaration(
                name="get_order_status",
                description=(
                    "Get detailed status of a customer order including items, SLA deadline status, "
                    "fulfillment center, shipping details, and any linked support tickets. "
                    "Order format: ORD-2026-1001 through ORD-2026-1025."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "order_id": types.Schema(
                            type=types.Type.STRING,
                            description="Order number (e.g., 'ORD-2026-1017') or numeric order ID.",
                        ),
                    },
                    required=["order_id"],
                ),
            ),
            types.FunctionDeclaration(
                name="record_inventory_movement",
                description=(
                    "Record an inventory stock movement (restock, damage write-off, stock count adjustment, etc.). "
                    "IMPORTANT: This is a WRITE operation that modifies database state. Always confirm details with "
                    "the user by reading them back before executing. "
                    "delta_qty is positive for inbound (restock) and negative for outbound (writeoff/pack)."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "sku": types.Schema(type=types.Type.STRING, description="Product SKU code (e.g., 'SKU-101')."),
                        "fulfillment_center": types.Schema(type=types.Type.STRING, description="Fulfillment center (e.g., 'FC-NORTH-DELHI')."),
                        "delta_qty": types.Schema(type=types.Type.INTEGER, description="Quantity change: positive for inbound, negative for outbound."),
                        "reason": types.Schema(
                            type=types.Type.STRING,
                            description="Movement reason: 'restock', 'reservation', 'damage_writeoff', 'stock_count', 'order_pack', or 'return_restock'.",
                        ),
                        "reference_id": types.Schema(type=types.Type.STRING, description="Optional reference ID (PO number, ticket number, etc.)."),
                        "notes": types.Schema(type=types.Type.STRING, description="Optional notes explaining the movement."),
                    },
                    required=["sku", "fulfillment_center", "delta_qty", "reason"],
                ),
            ),
            types.FunctionDeclaration(
                name="create_support_ticket",
                description=(
                    "Create a new support ticket for warehouse operational issues. "
                    "IMPORTANT: This is a WRITE operation. Always confirm the ticket details with the user before creating. "
                    "Categories: 'damaged_item', 'stock_mismatch', 'carrier_delay', 'pick_pack_error', 'general_query'. "
                    "Priorities: 'low', 'medium', 'high', 'urgent'."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "title": types.Schema(type=types.Type.STRING, description="Short summary of the issue (max 255 chars)."),
                        "category": types.Schema(type=types.Type.STRING, description="Ticket category."),
                        "priority": types.Schema(type=types.Type.STRING, description="Priority level (default: 'medium')."),
                        "order_id": types.Schema(type=types.Type.STRING, description="Optional linked order number (e.g., 'ORD-2026-1017')."),
                        "sku": types.Schema(type=types.Type.STRING, description="Optional linked product SKU (e.g., 'SKU-101')."),
                        "description": types.Schema(type=types.Type.STRING, description="Detailed description of the issue."),
                    },
                    required=["title", "category"],
                ),
            ),
        ]),
    ]
    return tools
