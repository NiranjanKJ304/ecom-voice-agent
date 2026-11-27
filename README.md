# eCommerce Operations Voice-to-Voice Agent

A real-time, voice-to-voice eCommerce Operations Knowledge & Decision Agent built on Google Gemini Live API (`gemini-3.8-live`), PostgreSQL (`ecom_voice_db`), and a warehouse knowledge base.

---

## Architecture Overview

```
Browser UI (Web Audio 16kHz PCM mic / 24kHz PCM speaker)
    ↕ (WebSocket /ws/voice)
FastAPI Backend Server
    ↕ (Bidirectional Streaming API - bidiGenerateContent)
Gemini Live API (gemini-3.8-live)
    ↕ (Function Calling)
Backend Tools Dispatcher
    ├── RAG Search (TF-IDF over knowledge_docs/*.md)
    └── PostgreSQL DB Pool (ecom_voice_db)
         ├── products & inventory_stock
         ├── orders & order_items
         ├── inventory_ledger (audit trail)
         └── support_tickets
```

---

## Features

- **Bidirectional Live Audio Streaming**: Low-latency 16kHz raw PCM mic input streamed to Gemini Live API and 24kHz synthesized audio played in real time.
- **Multilingual & Code-Switched Speech**: Understands and replies naturally in English, Hindi, Tanglish, Hinglish, and other regional Indian language mixes.
- **Spoken Read-Back & Confirmation Guardrail**: Before performing write operations (`record_inventory_movement`, `create_support_ticket`), the agent reads back key details and asks for explicit confirmation before committing to PostgreSQL.
- **RAG Knowledge Retrieval**: TF-IDF semantic search across warehouse standard operating procedures (SOPs) and historical incident postmortems with document and section citations.
- **ACID Transactional Safety**: Stock adjustments update warehouse balances and append audit records to `inventory_ledger` within a single transaction, preventing negative balances or phantom inventory.
- **Live Operations Dashboard**: Browser UI displays live low-stock alerts, recent ledger transactions, support tickets, and an SOP note drafter.

---

## Project Structure

```
├── backend/
│   ├── db.py                 # Thread-safe PostgreSQL pool (psycopg2)
│   ├── check_db.py           # Database connectivity & health diagnostic CLI
│   ├── schema.sql            # Relational schema (6 tables, foreign keys, indexes)
│   ├── seed_data.py          # Idempotent seeder (30 SKUs, stock, orders, ledger, tickets)
│   ├── rag.py                # Lightweight TF-IDF RAG over knowledge_docs/*.md
│   ├── tools.py              # 5 database/RAG action tools + Gemini function declarations
│   ├── live_agent.py         # Gemini Live API bidirectional audio agent + metrics tracker
│   ├── server.py             # FastAPI + WebSocket server (/ws/voice, /api/dashboard)
│   └── test_tools_cli.py     # Comprehensive 14-test verification suite
├── frontend/
│   └── index.html            # Single-page web UI (mic capture, speaker, live dashboard)
├── knowledge_docs/           # 7 SOP & incident postmortem Markdown documents
│   ├── fulfillment_sop.md
│   ├── bin_transfer_rules.md
│   ├── damage_writeoff_policy.md
│   ├── sla_escalation_guidelines.md
│   ├── stock_mismatch_protocol.md
│   ├── carrier_delays_and_rto_sop.md
│   └── incident_notes_q4.md
├── .env.example              # Environment variables template
├── requirements.txt          # Python dependencies
├── TECHNICAL_ARCHITECTURE.md # Deep-dive technical working & pipeline internals
└── README.md
```

> 📖 **Deep Dive**: For full details on the audio pipeline, WebSocket message schemas, Gemini Live session management, and ACID transaction boundaries, see [TECHNICAL_ARCHITECTURE.md](TECHNICAL_ARCHITECTURE.md).

---

## Quickstart

### 1. Prerequisites
- Python 3.10+
- PostgreSQL 15+ running locally or remotely

### 2. Installation
```bash
git clone https://github.com/NiranjanKJ304/ecom-voice-agent.git
cd ecom-voice-agent

pip install -r requirements.txt
```

### 3. Environment Configuration
Copy the template and configure your credentials:
```bash
cp .env.example .env
```

Edit `.env`:
```env
# PostgreSQL Configuration
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_DB=ecom_voice_db
POSTGRES_USER=postgres
POSTGRES_PASSWORD=your_postgres_password
POSTGRES_SSLMODE=prefer

# Gemini Live API Configuration
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_LIVE_MODEL=gemini-3.8-live

# Server Configuration
SERVER_PORT=8000
```

### 4. Database Setup & Seeding
```bash
# Verify connection
python backend/check_db.py

# Seed initial catalog, inventory, orders, audit ledger, and tickets
python backend/seed_data.py
```

### 5. Run Verification Tests
```bash
python backend/test_tools_cli.py
```

### 6. Start the Server
```bash
python backend/server.py
```

Open your browser at **[http://localhost:8000](http://localhost:8000)** and click the **🎤 Microphone** button to start speaking.

---

## Example Spoken Queries

- **Inventory Check**: *"Check inventory for SKU-101 in Delhi warehouse."*
- **SOP Lookup**: *"What is the policy for writing off damaged stock?"*
- **Order Tracking**: *"What is the status of order ORD-2026-1017? Has the SLA breached?"*
- **Multilingual / Hinglish**: *"Bhai, Mumbai warehouse mein SKU-120 ka kitna stock bacha hai?"*
- **Transactional Action with Spoken Confirmation**: *"Record a damage write-off of 2 units of SKU-101 at FC-NORTH-DELHI due to water damage."* (Agent reads back details and requires your verbal confirmation before updating the database).

---

## License
MIT License.
