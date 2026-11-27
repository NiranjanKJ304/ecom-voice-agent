"""
Idempotent Database Seeding Script for ecom_voice_db.

Inserts:
- 30 realistic eCommerce SKUs across Electronics, Apparel, Home & Kitchen, and FMCG.
- Multi-fulfillment center inventory stock with intentional low-stock and near-reorder alerts.
- 25 orders with associated order_items across all fulfillment statuses ('pending', 'packed', 'shipped', 'delayed', 'rto', 'delivered').
- Realistic SLA deadlines (including breached deadlines for delayed orders).
- Immutable inventory_ledger audit records aligning with current stock.
- 12 real-world support tickets linked to orders, SKUs, and warehouse bins.

Usage:
    python backend/seed_data.py
"""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Tuple

# Ensure project root is available on sys.path
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from backend.db import get_db_connection, close_pool

# Current reference timestamp for deterministic seed data
NOW = datetime.now(timezone.utc)

# ============================================================================
# 1. 30 Realistic eCommerce Products
# ============================================================================
PRODUCTS_DATA = [
    # Electronics (SKU-101 to SKU-108)
    ("SKU-101", "Wireless Noise-Canceling Headphones", "Electronics", "Over-ear Bluetooth 5.3 headphones with 40dB active noise cancellation and 40h battery.", 89.99, 45.00, 15),
    ("SKU-102", "Smart Fitness Tracker Watch", "Electronics", "AMOLED fitness smartwatch with SpO2, heart rate monitor, and 5ATM water resistance.", 49.99, 22.50, 20),
    ("SKU-103", "65W GaN Fast USB-C Charger", "Electronics", "Ultra-compact dual port USB-C and USB-A GaN wall charger supporting PD 3.0 and PPS.", 29.99, 11.00, 25),
    ("SKU-104", "Ergonomic Wireless Mouse", "Electronics", "2.4GHz and Bluetooth dual-mode silent ergonomic mouse with adjustable 4000 DPI.", 24.99, 9.50, 20),
    ("SKU-105", "RGB Mechanical Gaming Keyboard", "Electronics", "Tenkeyless mechanical keyboard with hot-swappable tactile red switches and RGB backlight.", 69.99, 32.00, 12),
    ("SKU-106", "20000mAh Portable Power Bank", "Electronics", "High-capacity power bank with 22.5W fast charging, LED display, and triple outputs.", 34.99, 16.00, 20),
    ("SKU-107", "Waterproof Bluetooth Speaker", "Electronics", "IPX7 waterproof portable speaker with 16W stereo sound and 12-hour continuous playtime.", 39.99, 18.00, 15),
    ("SKU-108", "Braided 4K HDMI 2.1 Cable 2M", "Electronics", "Ultra high speed 48Gbps nylon braided HDMI cable supporting 8K@60Hz and 4K@120Hz.", 14.99, 4.20, 30),

    # Apparel (SKU-109 to SKU-116)
    ("SKU-109", "Classic Crewneck T-Shirt Black L", "Apparel", "100% combed ringspun cotton pre-shrunk daily wear t-shirt in jet black size large.", 19.99, 6.00, 30),
    ("SKU-110", "Classic Crewneck T-Shirt White M", "Apparel", "100% breathable organic cotton daily wear t-shirt in pure white size medium.", 19.99, 6.00, 30),
    ("SKU-111", "Slim-Fit Stretch Denim Jeans 32W", "Apparel", "Comfort stretch denim with five-pocket styling and reinforced stitching.", 44.99, 18.00, 20),
    ("SKU-112", "Cushioned Running Socks 3-Pack", "Apparel", "Moisture-wicking anti-blister athletic socks with arch support and heel padding.", 12.99, 3.50, 25),
    ("SKU-113", "Polar Fleece Zip-Up Hoodie Grey L", "Apparel", "Heavyweight 320 GSM brushed fleece jacket with kangaroo pockets and lined hood.", 39.99, 16.50, 15),
    ("SKU-114", "Polar Fleece Zip-Up Hoodie Black M", "Apparel", "Heavyweight 320 GSM brushed fleece jacket in matte black size medium.", 39.99, 16.50, 15),
    ("SKU-115", "Polar Fleece Zip-Up Hoodie Black L", "Apparel", "Heavyweight 320 GSM brushed fleece jacket in matte black size large.", 39.99, 16.50, 15),
    ("SKU-116", "Quick-Dry Athletic Shorts M", "Apparel", "Lightweight running and gym shorts with zippered pockets and breathable liner.", 22.99, 7.50, 20),

    # Home & Kitchen (SKU-117 to SKU-123)
    ("SKU-117", "Insulated Stainless Steel Water Bottle 1L", "Home & Kitchen", "Double-wall vacuum insulated stainless steel flask keeping cold for 24h, hot for 12h.", 21.99, 8.20, 20),
    ("SKU-118", "Pre-Seasoned Cast Iron Skillet 10-Inch", "Home & Kitchen", "Heavy-duty cast iron pan with dual pour spouts, induction and oven compatible.", 32.99, 13.00, 15),
    ("SKU-119", "Borosilicate Glass French Press 800ml", "Home & Kitchen", "Heat-resistant glass coffee press with 4-level stainless steel filtration plunger.", 27.99, 10.50, 15),
    ("SKU-120", "German Steel Chef Knife 8-Inch", "Home & Kitchen", "High-carbon stainless steel precision-forged kitchen knife with ergonomic Pakkawood handle.", 34.99, 12.00, 10),
    ("SKU-121", "Silicone Baking Mat Set of 2", "Home & Kitchen", "Food-grade non-stick silicone baking sheets resistant from -40F to 480F.", 16.99, 5.00, 25),
    ("SKU-122", "Airtight Food Storage Containers 6-Pack", "Home & Kitchen", "BPA-free stackable pantry storage canisters with locking lids and chalkboard labels.", 29.99, 11.50, 18),
    ("SKU-123", "Microfiber Cleaning Towels 4-Pack", "Home & Kitchen", "Scratch-free ultra-absorbent microfiber towels for car detailing and kitchen surfaces.", 13.99, 3.80, 30),

    # FMCG & Personal Care (SKU-124 to SKU-130)
    ("SKU-124", "Organic Darjeeling Green Tea 100 Bags", "FMCG", "Single-origin whole leaf green tea bags rich in natural antioxidants.", 14.99, 5.20, 30),
    ("SKU-125", "Roasted Almond Dark Chocolate Bars 6-Pack", "FMCG", "70% cocoa artisanal dark chocolate bars with roasted California almonds.", 18.99, 7.00, 25),
    ("SKU-126", "Sulfate-Free Moisturizing Body Wash 500ml", "FMCG", "Nourishing aloe vera and shea butter body wash for sensitive skin.", 11.99, 3.60, 25),
    ("SKU-127", "Mineral SPF 50 Sunscreen Lotion 100ml", "FMCG", "Non-greasy broad spectrum zinc oxide sunscreen with water resistance for 80 minutes.", 15.99, 5.00, 25),
    ("SKU-128", "Herbal Tea Tree Anti-Dandruff Shampoo 400ml", "FMCG", "Purifying shampoo with Australian tea tree oil, ginger root, and peppermint extract.", 12.99, 4.00, 20),
    ("SKU-129", "Activated Charcoal Whitening Toothpaste 150g", "FMCG", "Fluoride-free natural bamboo charcoal whitening toothpaste with organic spearmint.", 8.99, 2.40, 40),
    ("SKU-130", "Pure Cold-Pressed Virgin Coconut Oil 500ml", "FMCG", "100% raw unrefined organic coconut oil for dietary nutrition, hair, and skincare.", 10.99, 3.80, 30),
]


def seed_database() -> Dict[str, int]:
    """
    Main seeding routine executed within a single idempotent transaction.
    """
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            # ----------------------------------------------------------------
            # 1. Upsert Products
            # ----------------------------------------------------------------
            print("→ Seeding 30 Products...")
            product_id_map: Dict[str, int] = {}
            for item in PRODUCTS_DATA:
                sku, name, cat, desc, price, cost, reorder = item
                cur.execute(
                    """
                    INSERT INTO products (sku, name, category, description, unit_price, cost_price, reorder_threshold)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (sku) DO UPDATE SET
                        name = EXCLUDED.name,
                        category = EXCLUDED.category,
                        description = EXCLUDED.description,
                        unit_price = EXCLUDED.unit_price,
                        cost_price = EXCLUDED.cost_price,
                        reorder_threshold = EXCLUDED.reorder_threshold,
                        updated_at = CURRENT_TIMESTAMP
                    RETURNING id, sku;
                    """,
                    (sku, name, cat, desc, price, cost, reorder),
                )
                pid, psku = cur.fetchone()
                product_id_map[psku] = pid

            # ----------------------------------------------------------------
            # 2. Upsert Inventory Stock across 3 Fulfillment Centers
            # ----------------------------------------------------------------
            print("→ Seeding Inventory Stock with deliberate low-stock alerts...")
            # Structure: (sku, fc, zone, bin_id, available_qty, reserved_qty, damaged_qty)
            # Deliberate alert items:
            #   SKU-101: 3 avail (threshold 15) -> CRITICAL LOW STOCK
            #   SKU-105: 8 avail (threshold 12) -> NEAR REORDER
            #   SKU-112: 4 avail (threshold 25) -> CRITICAL LOW STOCK
            #   SKU-120: 2 avail (threshold 10) -> CRITICAL LOW STOCK
            #   SKU-124: 5 avail (threshold 30) -> CRITICAL LOW STOCK
            #   SKU-127: 7 avail (threshold 25) -> CRITICAL LOW STOCK
            STOCK_DATA = [
                # FC-NORTH-DELHI (Main Northern Hub)
                ("SKU-101", "FC-NORTH-DELHI", "Zone-A", "BIN-A1", 3, 4, 1),    # CRITICAL ALERT
                ("SKU-102", "FC-NORTH-DELHI", "Zone-A", "BIN-A2", 45, 6, 0),
                ("SKU-103", "FC-NORTH-DELHI", "Zone-A", "BIN-A3", 85, 10, 0),
                ("SKU-104", "FC-NORTH-DELHI", "Zone-A", "BIN-A4", 60, 5, 0),
                ("SKU-105", "FC-NORTH-DELHI", "Zone-B", "BIN-B1", 8, 3, 0),    # NEAR REORDER
                ("SKU-106", "FC-NORTH-DELHI", "Zone-B", "BIN-B2", 35, 4, 1),
                ("SKU-107", "FC-NORTH-DELHI", "Zone-B", "BIN-B3", 28, 2, 0),
                ("SKU-108", "FC-NORTH-DELHI", "Zone-B", "BIN-B4", 95, 8, 2),
                ("SKU-109", "FC-NORTH-DELHI", "Zone-C", "BIN-C1", 70, 12, 0),
                ("SKU-110", "FC-NORTH-DELHI", "Zone-C", "BIN-C2", 65, 8, 0),
                ("SKU-111", "FC-NORTH-DELHI", "Zone-C", "BIN-C3", 40, 5, 0),
                ("SKU-112", "FC-NORTH-DELHI", "Zone-C", "BIN-C4", 4, 6, 0),    # CRITICAL ALERT
                ("SKU-113", "FC-NORTH-DELHI", "Zone-D", "BIN-D1", 25, 4, 0),
                ("SKU-114", "FC-NORTH-DELHI", "Zone-D", "BIN-D2", 30, 5, 0),
                ("SKU-115", "FC-NORTH-DELHI", "Zone-D", "BIN-D3", 32, 3, 0),

                # FC-WEST-MUMBAI (Western Coastal Hub)
                ("SKU-116", "FC-WEST-MUMBAI", "Zone-A", "BIN-A1", 42, 6, 0),
                ("SKU-117", "FC-WEST-MUMBAI", "Zone-A", "BIN-A2", 55, 8, 0),
                ("SKU-118", "FC-WEST-MUMBAI", "Zone-A", "BIN-A3", 38, 4, 0),
                ("SKU-119", "FC-WEST-MUMBAI", "Zone-A", "BIN-A4", 24, 3, 2),
                ("SKU-120", "FC-WEST-MUMBAI", "Zone-B", "BIN-B1", 2, 2, 0),    # CRITICAL ALERT
                ("SKU-121", "FC-WEST-MUMBAI", "Zone-B", "BIN-B2", 64, 5, 0),
                ("SKU-122", "FC-WEST-MUMBAI", "Zone-B", "BIN-B3", 48, 6, 0),
                ("SKU-123", "FC-WEST-MUMBAI", "Zone-B", "BIN-B4", 80, 10, 18), # Inc. water damage
                ("SKU-124", "FC-WEST-MUMBAI", "Zone-C", "BIN-C1", 5, 5, 0),    # CRITICAL ALERT
                ("SKU-125", "FC-WEST-MUMBAI", "Zone-C", "BIN-C2", 52, 7, 0),

                # FC-SOUTH-BLR (Southern Tech & FMCG Hub)
                ("SKU-126", "FC-SOUTH-BLR", "Zone-A", "BIN-A1", 75, 8, 0),
                ("SKU-127", "FC-SOUTH-BLR", "Zone-A", "BIN-A2", 7, 4, 0),     # CRITICAL ALERT
                ("SKU-128", "FC-SOUTH-BLR", "Zone-A", "BIN-A3", 58, 6, 0),
                ("SKU-129", "FC-SOUTH-BLR", "Zone-B", "BIN-B1", 110, 15, 0),
                ("SKU-130", "FC-SOUTH-BLR", "Zone-B", "BIN-B2", 90, 10, 0),
                ("SKU-101", "FC-SOUTH-BLR", "Zone-B", "BIN-B3", 22, 3, 0),
                ("SKU-103", "FC-SOUTH-BLR", "Zone-B", "BIN-B4", 40, 5, 0),
                ("SKU-106", "FC-SOUTH-BLR", "Zone-C", "BIN-C1", 30, 4, 0),
                ("SKU-112", "FC-SOUTH-BLR", "Zone-C", "BIN-C2", 35, 5, 0),
                ("SKU-117", "FC-SOUTH-BLR", "Zone-C", "BIN-C3", 45, 6, 0),
            ]

            for s_sku, s_fc, s_zone, s_bin, s_avail, s_res, s_dmg in STOCK_DATA:
                p_id = product_id_map[s_sku]
                cur.execute(
                    """
                    INSERT INTO inventory_stock (product_id, sku, fulfillment_center, zone, bin_id, available_qty, reserved_qty, damaged_qty)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (product_id, fulfillment_center, bin_id) DO UPDATE SET
                        available_qty = EXCLUDED.available_qty,
                        reserved_qty = EXCLUDED.reserved_qty,
                        damaged_qty = EXCLUDED.damaged_qty,
                        updated_at = CURRENT_TIMESTAMP;
                    """,
                    (p_id, s_sku, s_fc, s_zone, s_bin, s_avail, s_res, s_dmg),
                )

            # ----------------------------------------------------------------
            # 3. Upsert 25 Realistic Orders & Matching Order Items
            # ----------------------------------------------------------------
            print("→ Seeding 25 Orders with varied fulfillment statuses & SLAs...")
            # (order_num, cust_name, phone, email, address, fc, status, hours_ago_created, sla_hours_from_created)
            ORDERS_DATA = [
                # 5 Pending Orders (within SLA)
                ("ORD-2026-1001", "Aarav Sharma", "+91-98110-12345", "aarav.sharma@example.com", "Flat 402, Lotus Towers, Sector 62, Noida, UP", "FC-NORTH-DELHI", "pending", 2, 4),
                ("ORD-2026-1002", "Priya Patel", "+91-98220-23456", "priya.patel@example.com", "B-12 Palm Grove Society, Andheri West, Mumbai, MH", "FC-WEST-MUMBAI", "pending", 1, 4),
                ("ORD-2026-1003", "Karan Malhotra", "+91-98330-34567", "karan.m@example.com", "Plot 45, Defense Colony, New Delhi, DL", "FC-NORTH-DELHI", "pending", 3, 24),
                ("ORD-2026-1004", "Deepika Iyer", "+91-98440-45678", "deepika.iyer@example.com", "Villa 8, Prestige Palms, Whitefield, Bengaluru, KA", "FC-SOUTH-BLR", "pending", 2, 24),
                ("ORD-2026-1005", "Rohan Gupta", "+91-98550-56789", "rohan.gupta@example.com", "House 102, Model Town, Ludhiana, PB", "FC-NORTH-DELHI", "pending", 1, 24),

                # 5 Packed Orders (ready for carrier pickup)
                ("ORD-2026-1006", "Ananya Deshmukh", "+91-98660-67890", "ananya.d@example.com", "704 Skyline Heights, Kothrud, Pune, MH", "FC-WEST-MUMBAI", "packed", 4, 6),
                ("ORD-2026-1007", "Vikram Rathore", "+91-98770-78901", "vikram.r@example.com", "C-19 Vaishali Nagar, Jaipur, RJ", "FC-NORTH-DELHI", "packed", 5, 8),
                ("ORD-2026-1008", "Sneha Nair", "+91-98880-89012", "sneha.nair@example.com", "12/4 Rose Gardens, Alwarpet, Chennai, TN", "FC-SOUTH-BLR", "packed", 3, 6),
                ("ORD-2026-1009", "Aditya Sen", "+91-98990-90123", "aditya.sen@example.com", "Flat 3B, Lake View Apts, Salt Lake, Kolkata, WB", "FC-NORTH-DELHI", "packed", 6, 12),
                ("ORD-2026-1010", "Pooja Hegde", "+91-98101-01234", "pooja.hegde@example.com", "55 Indiranagar 100ft Road, Bengaluru, KA", "FC-SOUTH-BLR", "packed", 4, 12),

                # 6 Shipped Orders (in transit)
                ("ORD-2026-1011", "Manish Varma", "+91-98202-12345", "manish.v@example.com", "201 Silver Arch, Bandra West, Mumbai, MH", "FC-WEST-MUMBAI", "shipped", 18, 24),
                ("ORD-2026-1012", "Neha Singhania", "+91-98303-23456", "neha.s@example.com", "Sector 14, Chandigarh, CH", "FC-NORTH-DELHI", "shipped", 22, 24),
                ("ORD-2026-1013", "Siddharth Rao", "+91-98404-34567", "sid.rao@example.com", "Jubilee Hills Road 36, Hyderabad, TS", "FC-SOUTH-BLR", "shipped", 20, 24),
                ("ORD-2026-1014", "Tanvi Joshi", "+91-98505-45678", "tanvi.j@example.com", "Shivaji Nagar, Nagpur, MH", "FC-WEST-MUMBAI", "shipped", 16, 24),
                ("ORD-2026-1015", "Gaurav Bansal", "+91-98606-56789", "gaurav.b@example.com", "Civil Lines, Kanpur, UP", "FC-NORTH-DELHI", "shipped", 24, 30),
                ("ORD-2026-1016", "Divya Menon", "+91-98707-67890", "divya.m@example.com", "Marine Drive, Kochi, KL", "FC-SOUTH-BLR", "shipped", 14, 24),

                # 5 Delayed Orders (breached SLA deadline for voice escalation testing)
                ("ORD-2026-1017", "Rajesh Khanna", "+91-98808-78901", "rajesh.k@example.com", "B-44 Greater Kailash 1, New Delhi, DL", "FC-NORTH-DELHI", "delayed", 36, 12),
                ("ORD-2026-1018", "Meera Nambiar", "+91-98909-89012", "meera.n@example.com", "Koramangala 4th Block, Bengaluru, KA", "FC-SOUTH-BLR", "delayed", 40, 16),
                ("ORD-2026-1019", "Arjun Kapoor", "+91-98111-90123", "arjun.k@example.com", "Hiranandani Gardens, Powai, Mumbai, MH", "FC-WEST-MUMBAI", "delayed", 48, 20),
                ("ORD-2026-1020", "Simran Chawla", "+91-98222-01234", "simran.c@example.com", "Rajpur Road, Dehradun, UK", "FC-NORTH-DELHI", "delayed", 50, 24),
                ("ORD-2026-1021", "Nikhil Dsouza", "+91-98333-12345", "nikhil.d@example.com", "Panjim Miramar Beach Road, Goa, GA", "FC-WEST-MUMBAI", "delayed", 52, 24),

                # 2 RTO (Return to Origin) Orders
                ("ORD-2026-1022", "Rahul Bhatia", "+91-98444-23456", "rahul.b@example.com", "Doorstep Refusal: House 7, Sector 9, Faridabad, HR", "FC-NORTH-DELHI", "rto", 72, 24),
                ("ORD-2026-1023", "Shreya Goshal", "+91-98555-34567", "shreya.g@example.com", "Incorrect Address: Lane 4, Banjara Hills, Hyderabad, TS", "FC-SOUTH-BLR", "rto", 80, 24),

                # 2 Delivered Orders (completed)
                ("ORD-2026-1024", "Kunal Shah", "+91-98666-45678", "kunal.shah@example.com", "14 Juhu Tara Road, Mumbai, MH", "FC-WEST-MUMBAI", "delivered", 96, 48),
                ("ORD-2026-1025", "Swati Mukherjee", "+91-98777-56789", "swati.m@example.com", "Southern Avenue, Kolkata, WB", "FC-NORTH-DELHI", "delivered", 110, 48),
            ]

            order_id_map: Dict[str, int] = {}
            for o_data in ORDERS_DATA:
                onum, cname, phone, email, addr, fc, status, h_ago, sla_h = o_data
                created_ts = NOW - timedelta(hours=h_ago)
                sla_ts = created_ts + timedelta(hours=sla_h)
                shipped_ts = created_ts + timedelta(hours=2) if status in ("shipped", "delayed", "rto", "delivered") else None
                delivered_ts = created_ts + timedelta(hours=24) if status == "delivered" else None

                cur.execute(
                    """
                    INSERT INTO orders (order_number, customer_name, customer_phone, customer_email, shipping_address, fulfillment_center, status, created_at, sla_deadline, shipped_at, delivered_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (order_number) DO UPDATE SET
                        customer_name = EXCLUDED.customer_name,
                        customer_phone = EXCLUDED.customer_phone,
                        customer_email = EXCLUDED.customer_email,
                        shipping_address = EXCLUDED.shipping_address,
                        fulfillment_center = EXCLUDED.fulfillment_center,
                        status = EXCLUDED.status,
                        sla_deadline = EXCLUDED.sla_deadline,
                        updated_at = CURRENT_TIMESTAMP
                    RETURNING id, order_number;
                    """,
                    (onum, cname, phone, email, addr, fc, status, created_ts, sla_ts, shipped_ts, delivered_ts),
                )
                oid, o_num = cur.fetchone()
                order_id_map[o_num] = oid

            # ----------------------------------------------------------------
            # 4. Insert Matching Order Items & Compute Order Totals
            # ----------------------------------------------------------------
            print("→ Seeding Matching Order Items...")
            # Items mapping: (order_num, list of (sku, qty, unit_price))
            ORDER_ITEMS_DATA = [
                ("ORD-2026-1001", [("SKU-101", 1, 89.99), ("SKU-108", 2, 14.99)]),
                ("ORD-2026-1002", [("SKU-102", 1, 49.99)]),
                ("ORD-2026-1003", [("SKU-101", 1, 89.99), ("SKU-103", 1, 29.99)]),
                ("ORD-2026-1004", [("SKU-114", 1, 39.99), ("SKU-111", 1, 44.99)]),
                ("ORD-2026-1005", [("SKU-105", 1, 69.99), ("SKU-104", 1, 24.99)]),
                ("ORD-2026-1006", [("SKU-109", 2, 19.99), ("SKU-112", 2, 12.99)]),
                ("ORD-2026-1007", [("SKU-119", 1, 27.99), ("SKU-117", 1, 21.99)]),
                ("ORD-2026-1008", [("SKU-126", 2, 11.99), ("SKU-128", 1, 12.99)]),
                ("ORD-2026-1009", [("SKU-106", 1, 34.99), ("SKU-103", 2, 29.99)]),
                ("ORD-2026-1010", [("SKU-127", 2, 15.99), ("SKU-129", 3, 8.99)]),
                ("ORD-2026-1011", [("SKU-117", 2, 21.99), ("SKU-121", 1, 16.99)]),
                ("ORD-2026-1012", [("SKU-108", 3, 14.99)]),
                ("ORD-2026-1013", [("SKU-124", 2, 14.99), ("SKU-125", 2, 18.99)]),
                ("ORD-2026-1014", [("SKU-118", 1, 32.99), ("SKU-120", 1, 34.99)]),
                ("ORD-2026-1015", [("SKU-113", 1, 39.99), ("SKU-110", 2, 19.99)]),
                ("ORD-2026-1016", [("SKU-130", 2, 10.99), ("SKU-128", 1, 12.99)]),
                ("ORD-2026-1017", [("SKU-101", 1, 89.99), ("SKU-105", 1, 69.99)]), # Delayed
                ("ORD-2026-1018", [("SKU-127", 1, 15.99), ("SKU-112", 1, 12.99)]), # Delayed
                ("ORD-2026-1019", [("SKU-122", 1, 29.99), ("SKU-119", 1, 27.99)]), # Delayed
                ("ORD-2026-1020", [("SKU-107", 1, 39.99)]),                         # Delayed
                ("ORD-2026-1021", [("SKU-116", 2, 22.99)]),                         # Delayed
                ("ORD-2026-1022", [("SKU-115", 1, 39.99)]),                         # RTO
                ("ORD-2026-1023", [("SKU-125", 3, 18.99)]),                         # RTO
                ("ORD-2026-1024", [("SKU-102", 1, 49.99), ("SKU-106", 1, 34.99)]), # Delivered
                ("ORD-2026-1025", [("SKU-109", 1, 19.99), ("SKU-111", 1, 44.99)]), # Delivered
            ]

            for onum, items in ORDER_ITEMS_DATA:
                oid = order_id_map[onum]
                order_total = 0.0
                for sku, qty, price in items:
                    pid = product_id_map[sku]
                    subtotal = round(qty * price, 2)
                    order_total += subtotal
                    cur.execute(
                        """
                        INSERT INTO order_items (order_id, product_id, sku, quantity, unit_price, subtotal)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT (order_id, product_id) DO UPDATE SET
                            quantity = EXCLUDED.quantity,
                            unit_price = EXCLUDED.unit_price,
                            subtotal = EXCLUDED.subtotal;
                        """,
                        (oid, pid, sku, qty, price, subtotal),
                    )
                # Update total_amount on order
                cur.execute(
                    "UPDATE orders SET total_amount = %s WHERE id = %s;",
                    (round(order_total, 2), oid),
                )

            # ----------------------------------------------------------------
            # 5. Insert Initial Inventory Ledger Audit Records
            # ----------------------------------------------------------------
            print("→ Seeding Inventory Ledger Audit Trails...")
            LEDGER_ENTRIES = [
                ("SKU-101", "FC-NORTH-DELHI", "BIN-A1", "restock", 50, 50, "PO-INW-8801", "Initial supplier intake from AudioTech Ltd."),
                ("SKU-101", "FC-NORTH-DELHI", "BIN-A1", "order_pack", -46, 4, "WAVE-DEL-401", "Dispatched units for wave picking."),
                ("SKU-101", "FC-NORTH-DELHI", "BIN-A1", "damage_writeoff", -1, 3, "TICK-2026-001", "Dent in outer packaging during staging."),
                ("SKU-105", "FC-NORTH-DELHI", "BIN-B1", "restock", 20, 20, "PO-INW-8802", "Supplier batch intake from KeyForge Inc."),
                ("SKU-105", "FC-NORTH-DELHI", "BIN-B1", "order_pack", -12, 8, "WAVE-DEL-402", "Batch wave pick for festive sale."),
                ("SKU-112", "FC-NORTH-DELHI", "BIN-C4", "restock", 30, 30, "PO-INW-8805", "Initial textile carton delivery."),
                ("SKU-112", "FC-NORTH-DELHI", "BIN-C4", "order_pack", -26, 4, "WAVE-DEL-403", "Wave picks. Stock now at critical alert."),
                ("SKU-119", "FC-WEST-MUMBAI", "BIN-A4", "restock", 40, 40, "PO-INW-8810", "Glassware intake pallet."),
                ("SKU-119", "FC-WEST-MUMBAI", "BIN-A4", "damage_writeoff", -2, 38, "TICK-2026-002", "Cracked plungers identified during QC."),
                ("SKU-120", "FC-WEST-MUMBAI", "BIN-B1", "restock", 15, 15, "PO-INW-8812", "Chef knives delivery."),
                ("SKU-120", "FC-WEST-MUMBAI", "BIN-B1", "order_pack", -13, 2, "WAVE-MUM-105", "Stock at critical reorder boundary."),
                ("SKU-123", "FC-WEST-MUMBAI", "BIN-B4", "damage_writeoff", -18, 80, "TICK-2026-004", "Water seepage incident write-off."),
                ("SKU-124", "FC-WEST-MUMBAI", "BIN-C1", "restock", 25, 25, "PO-INW-8815", "Tea cartons pallet intake."),
                ("SKU-124", "FC-WEST-MUMBAI", "BIN-C1", "order_pack", -20, 5, "WAVE-MUM-108", "High velocity orders. Reorder required."),
                ("SKU-127", "FC-SOUTH-BLR", "BIN-A2", "restock", 20, 20, "PO-INW-8820", "Sunscreen summer batch intake."),
                ("SKU-127", "FC-SOUTH-BLR", "BIN-A2", "order_pack", -13, 7, "WAVE-BLR-202", "Near reorder threshold alert."),
                ("SKU-115", "FC-NORTH-DELHI", "BIN-D3", "return_restock", 1, 33, "ORD-2026-1022", "RTO package inspected, intact, returned to active stock."),
                ("SKU-102", "FC-NORTH-DELHI", "BIN-A2", "stock_count", 0, 45, "AUDIT-2026-Q4", "Scheduled quarterly cycle count verified."),
            ]

            for l_sku, l_fc, l_bin, l_ttype, l_qchg, l_bal, l_ref, l_notes in LEDGER_ENTRIES:
                p_id = product_id_map[l_sku]
                # Check if this exact reference and type already exists to keep idempotent
                cur.execute(
                    """
                    SELECT id FROM inventory_ledger
                    WHERE sku = %s AND fulfillment_center = %s AND transaction_type = %s AND reference_id = %s;
                    """,
                    (l_sku, l_fc, l_ttype, l_ref),
                )
                existing_entry = cur.fetchone()
                if not existing_entry:
                    cur.execute(
                        """
                        INSERT INTO inventory_ledger (product_id, sku, fulfillment_center, bin_id, transaction_type, quantity_change, balance_after, reference_id, notes)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s);
                        """,
                        (p_id, l_sku, l_fc, l_bin, l_ttype, l_qchg, l_bal, l_ref, l_notes),
                    )

            # ----------------------------------------------------------------
            # 6. Upsert 12 Realistic Support Tickets
            # ----------------------------------------------------------------
            print("→ Seeding 12 Real-World Support Tickets...")
            # (ticket_num, order_num, sku, fc, bin_id, category, priority, status, summary, desc, reported_by, assigned_to)
            TICKETS_DATA = [
                (
                    "TICK-2026-001", "ORD-2026-1003", "SKU-101", "FC-NORTH-DELHI", "BIN-A1",
                    "damaged_item", "high", "open",
                    "Dent in retail packaging of noise-canceling headphones",
                    "Customer received package with compressed outer box. Product functioning but requested replacement box.",
                    "Customer Voice Portal", "Suresh Kumar (Returns Lead)"
                ),
                (
                    "TICK-2026-002", "ORD-2026-1007", "SKU-119", "FC-NORTH-DELHI", "BIN-A4",
                    "damaged_item", "urgent", "in_progress",
                    "French Press arrived with hairline crack in borosilicate beaker",
                    "Customer called voice agent reporting broken glass upon unboxing. Urgent replacement dispatched.",
                    "Voice Agent Auto-Ticket", "Pooja Mehta (Tier 2 QC)"
                ),
                (
                    "TICK-2026-003", None, "SKU-101", "FC-NORTH-DELHI", "BIN-A1",
                    "stock_mismatch", "high", "open",
                    "Bin count mismatch during wave pick for SKU-101",
                    "HHT system showed 5 available, but picker found only 3 units in BIN-A1. Bin temporarily frozen for audit.",
                    "Ramesh (Order Picker #14)", "Floor Lead Delhi"
                ),
                (
                    "TICK-2026-004", None, "SKU-108", "FC-WEST-MUMBAI", "BIN-B3",
                    "damaged_item", "medium", "resolved",
                    "Zone B rain runoff moisture seepage across bin shelves",
                    "Heavy rain overflow from roof gutter affected 18 units of microfiber towels. Units scrapped via ledger.",
                    "Warehouse Maintenance", "Sunil Pawar (FC Lead Mumbai)"
                ),
                (
                    "TICK-2026-005", "ORD-2026-1017", "SKU-101", "FC-NORTH-DELHI", None,
                    "carrier_delay", "urgent", "escalated",
                    "Carrier trailer breakdown on Delhi-Agra expressway",
                    "Order ORD-2026-1017 delayed beyond SLA by 24h. BlueDart liaison contacted for alternate transit vehicle.",
                    "Logistics Watchdog Service", "Deepak Verma (Logistics Partner Liaison)"
                ),
                (
                    "TICK-2026-006", "ORD-2026-1018", "SKU-127", "FC-SOUTH-BLR", None,
                    "carrier_delay", "high", "in_progress",
                    "Package scanless at Bengaluru South Hub for > 36 hours",
                    "Customer inquired via voice assistant regarding status. Carrier trace requested.",
                    "Voice Agent Inbound Query", "Kiran Nair (Carrier Ops)"
                ),
                (
                    "TICK-2026-007", "ORD-2026-1022", "SKU-115", "FC-NORTH-DELHI", None,
                    "carrier_delay", "medium", "in_progress",
                    "Customer refused delivery at doorstep - RTO initiated",
                    "Courier attempted delivery twice; customer rejected stating changed mind. Package en route back to FC.",
                    "Carrier Webhook", "Reverse Logistics Desk"
                ),
                (
                    "TICK-2026-008", "ORD-2026-1004", "SKU-114", "FC-SOUTH-BLR", "BIN-D2",
                    "pick_pack_error", "high", "open",
                    "Picker scanned Size M instead of Size L hoodie",
                    "Wrong size tagged on supplier polybag outer sticker. Batch recalled from BIN-D2 for relabeling.",
                    "Anita Rao (QC Station 3)", "Vinod K (Apparel Lead)"
                ),
                (
                    "TICK-2026-009", "ORD-2026-1006", "SKU-109", "FC-WEST-MUMBAI", "BIN-A1",
                    "pick_pack_error", "medium", "resolved",
                    "Order packed 1 unit of SKU-109 instead of ordered quantity 2",
                    "Manifest error caught at weigh-scale check. Packer retrieved second unit prior to dispatch.",
                    "Weight Verification Scale 2", "Meenakshi (Pack Station Lead)"
                ),
                (
                    "TICK-2026-010", None, "SKU-112", "FC-NORTH-DELHI", "BIN-C4",
                    "stock_mismatch", "medium", "open",
                    "Discrepancy of 2 packs of running socks in BIN-C4",
                    "Spot count revealed 4 physical packs vs 6 recorded. Cycle count requested across Zone C.",
                    "Audit Inspector #02", "Floor Lead Delhi"
                ),
                (
                    "TICK-2026-011", None, None, "FC-NORTH-DELHI", None,
                    "carrier_delay", "urgent", "resolved",
                    "Delhivery line-haul vehicle missed 6 PM dispatch cut-off",
                    "32 cartons held over until morning air cargo shuttle. Escalation raised with regional hub manager.",
                    "Outbound Dock Master", "National Logistics Lead"
                ),
                (
                    "TICK-2026-012", None, "SKU-130", "FC-SOUTH-BLR", "BIN-B2",
                    "general_query", "low", "closed",
                    "Inbound supplier PO-8825 carton barcode scuffed",
                    "Barcodes reprinted and applied at receiving dock without stock delay.",
                    "Receiving Dock Operator", "Inbound Supervisor"
                ),
            ]

            for t_item in TICKETS_DATA:
                t_num, t_onum, t_sku, t_fc, t_bin, t_cat, t_prio, t_stat, t_sum, t_desc, t_rep, t_assign = t_item
                t_oid = order_id_map.get(t_onum) if t_onum else None
                t_pid = product_id_map.get(t_sku) if t_sku else None

                cur.execute(
                    """
                    INSERT INTO support_tickets (
                        ticket_number, order_id, product_id, sku, fulfillment_center,
                        bin_id, category, priority, status, issue_summary, description,
                        reported_by, assigned_to
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (ticket_number) DO UPDATE SET
                        order_id = EXCLUDED.order_id,
                        product_id = EXCLUDED.product_id,
                        sku = EXCLUDED.sku,
                        fulfillment_center = EXCLUDED.fulfillment_center,
                        bin_id = EXCLUDED.bin_id,
                        category = EXCLUDED.category,
                        priority = EXCLUDED.priority,
                        status = EXCLUDED.status,
                        issue_summary = EXCLUDED.issue_summary,
                        description = EXCLUDED.description,
                        assigned_to = EXCLUDED.assigned_to,
                        updated_at = CURRENT_TIMESTAMP;
                    """,
                    (t_num, t_oid, t_pid, t_sku, t_fc, t_bin, t_cat, t_prio, t_stat, t_sum, t_desc, t_rep, t_assign),
                )

    print("✔ Transaction committed successfully!")


def print_database_summary() -> None:
    """
    Prints a formatted, detailed verification summary of the seeded database.
    """
    with get_db_connection(commit_on_success=False) as conn:
        with conn.cursor() as cur:
            # 1. Row counts
            print("\n" + "=" * 70)
            print("  DATABASE STATE VERIFICATION & ROW COUNTS")
            print("=" * 70)

            tables = ["products", "inventory_stock", "orders", "order_items", "inventory_ledger", "support_tickets"]
            for tbl in tables:
                cur.execute(f"SELECT COUNT(*) FROM {tbl};")
                count = cur.fetchone()[0]
                print(f"  • {tbl:<20} : {count:>4} rows")

            # 2. Critical Low-Stock Items
            print("\n" + "-" * 70)
            print("  [VOICE ALERT TRIGGER] LOW-STOCK & REORDER BOUNDARY SKUs:")
            print("-" * 70)
            cur.execute(
                """
                SELECT p.sku, p.name, s.fulfillment_center, s.bin_id, s.available_qty, p.reorder_threshold
                FROM inventory_stock s
                JOIN products p ON s.product_id = p.id
                WHERE s.available_qty <= p.reorder_threshold
                ORDER BY s.available_qty ASC;
                """
            )
            low_stock_rows = cur.fetchall()
            for row in low_stock_rows:
                sku, name, fc, bin_id, avail, threshold = row
                alert = "🚨 CRITICAL LOW" if avail < (threshold / 2) else "⚠️ NEAR REORDER"
                print(f"  {alert:<17} | {sku} | Avail: {avail:>2} (Threshold: {threshold:>2}) | {fc} ({bin_id}) | {name[:32]}")

            # 3. Sample Delayed Orders
            print("\n" + "-" * 70)
            print("  [VOICE ALERT TRIGGER] SAMPLE DELAYED ORDERS (SLA BREACHED):")
            print("-" * 70)
            cur.execute(
                """
                SELECT order_number, customer_name, status, total_amount, sla_deadline, fulfillment_center
                FROM orders
                WHERE status = 'delayed'
                LIMIT 4;
                """
            )
            delayed_orders = cur.fetchall()
            for o in delayed_orders:
                onum, cname, status, total, sla, fc = o
                sla_str = sla.strftime("%Y-%m-%d %H:%M UTC") if sla else "N/A"
                print(f"  {onum} | {cname:<16} | Status: {status:<7} | ₹{total:>7.2f} | SLA: {sla_str} | {fc}")

            # 4. Sample Support Tickets
            print("\n" + "-" * 70)
            print("  SAMPLE ACTIVE SUPPORT TICKETS:")
            print("-" * 70)
            cur.execute(
                """
                SELECT ticket_number, category, priority, status, sku, issue_summary
                FROM support_tickets
                WHERE status IN ('open', 'escalated', 'in_progress')
                LIMIT 4;
                """
            )
            tickets = cur.fetchall()
            for t in tickets:
                tnum, cat, prio, stat, sku, summary = t
                sku_str = sku if sku else "N/A"
                print(f"  {tnum} | [{prio.upper():<6}] | {cat:<15} | SKU: {sku_str:<7} | {summary[:38]}")

            print("=" * 70)


def main() -> int:
    try:
        print("=" * 70)
        print("  Starting Seeding Process for ecom_voice_db...")
        print("=" * 70)
        seed_database()
        print_database_summary()
        print("🎉 Seeding and verification completed successfully!")
        return 0
    except Exception as e:
        print(f"\n❌ Error during seeding: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        return 1
    finally:
        close_pool()


if __name__ == "__main__":
    sys.exit(main())
