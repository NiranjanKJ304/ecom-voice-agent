# Technical Architecture & Background Processing Guide

This document provides a comprehensive technical breakdown of how the **eCommerce Voice-to-Voice Agent** operates under the hood, from real-time microphone capture to the Gemini Live bidirectional stream, database transactions, RAG retrieval, and audio playback.

---

## 1. High-Level Architecture

The system operates as a full-duplex, event-driven streaming pipeline across four distinct tiers:

```mermaid
sequenceDiagram
    autonumber
    actor User as Warehouse Operator
    participant UI as Browser (AudioContext & WebSockets)
    participant Server as FastAPI WebSocket Server (/ws/voice)
    participant Agent as LiveVoiceAgent (live_agent.py)
    participant Gemini as Gemini Live API (gemini-3.8-live)
    participant Tools as Tool Dispatcher (tools.py)
    participant RAG as RAG Engine (rag.py)
    participant DB as PostgreSQL (ecom_voice_db)

    User->>UI: Speaks ("Check stock for SKU-101 in Delhi")
    UI->>UI: Downsamples mic audio to 16kHz 16-bit PCM
    UI->>Server: WebSocket JSON: {"type": "audio", "data": "<base64>"}
    Server->>Agent: send_audio(pcm_bytes)
    Agent->>Gemini: send_realtime_input(audio=Blob(16kHz PCM))

    Gemini->>Agent: message.tool_call ("check_inventory", args: {"sku": "SKU-101", "fc": "FC-NORTH-DELHI"})
    Agent->>Server: WebSocket JSON: {"type": "tool_call", "status": "executing", ...}
    Server->>UI: Render live tool badge in UI
    Agent->>Tools: execute_tool("check_inventory", args)
    Tools->>DB: get_db_cursor() -> SQL query products + inventory_stock
    DB-->>Tools: Available: 3, Threshold: 15, Critical alert
    Tools-->>Agent: Result dict (3 units, reorder alert)
    Agent->>Gemini: send_tool_response(call_id, result)

    Gemini-->>Agent: Synthesized 24kHz PCM chunks + output_transcription
    Agent->>Server: on_audio(pcm_24k) & on_transcript(token)
    Server->>UI: WebSocket JSON: {"type": "audio"} & {"type": "transcript"}
    UI->>UI: Buffer float32 in Web Audio API queue
    UI->>User: Speaks synthesized audio through speakers & updates live transcript
```

---

## 2. Audio Pipeline & Real-Time Streaming

### 2.1 Audio Input (Browser → Server → Gemini)
1. **Microphone Acquisition**: The client requests raw audio via `navigator.mediaDevices.getUserMedia` with browser noise suppression and echo cancellation enabled.
2. **Audio Resampling**: A Web Audio `AudioContext` set to **16,000 Hz** captures the audio stream.
3. **PCM Encoding**: A `ScriptProcessorNode` intercepts Float32 audio samples in chunks of 4,096 samples (~256 ms intervals) and quantizes each sample to signed 16-bit integers (`Int16Array`, little-endian):
   $$\text{Int16} = \max(-32768, \min(32767, \text{sample} \times 32767))$$
4. **WebSocket Transmission**: The binary `Int16Array` buffer is base64-encoded and sent over the WebSocket:
   ```json
   { "type": "audio", "data": "//uQxA..." }
   ```
5. **Ingestion into Gemini**: The FastAPI server receives the base64 string, decodes it into raw PCM bytes, and calls:
   ```python
   await session.send_realtime_input(
       audio=types.Blob(data=pcm_data, mime_type="audio/pcm;rate=16000")
   )
   ```

### 2.2 Audio Output (Gemini → Server → Browser)
1. **Model Generation**: Gemini Live synthesizes audio in **24,000 Hz 16-bit mono PCM**.
2. **Chunk Streaming**: The background receive loop reads incoming messages containing `part.inline_data.data`.
3. **Dispatch to Client**: Audio chunks are immediately forwarded to the browser over WebSocket without buffering to minimize Time-to-First-Audio (TTFA).
4. **Browser Audio Queue**:
   - The browser decodes base64 into `Int16Array`.
   - Converts `Int16` to `Float32` normalized between `[-1.0, 1.0]`.
   - Enqueues chunks in a FIFO playback queue handled by a 24 kHz `AudioContext`.
   - When one buffer finishes playing (`source.onended`), the next chunk plays seamlessly to avoid gaps or clipping.

---

## 3. Gemini Live Agent Core (`backend/live_agent.py`)

### 3.1 Persistent Context Manager Lifecycle
In the `google-genai` SDK, `client.aio.live.connect()` returns an `@asynccontextmanager` generator. 

> [!IMPORTANT]
> If the reference to the context manager generator is overwritten or lost, Python's garbage collector (`__del__`) invokes `generator.close()`, which immediately terminates the underlying WebSocket by sending a `1000 (OK)` close frame.

The engine maintains a persistent reference to `self._cm`:
```python
self._cm = self._client.aio.live.connect(model=self._model, config=config)
self._session = await self._cm.__aenter__()  # Retains self._cm in memory
```

### 3.2 Continuous Multi-Turn Receive Loop
Standard SDK `session.receive()` is designed for single-turn interactions and exits as soon as `turn_complete=True` is received. In an interactive voice application, tool calls trigger an intermediate `turn_complete` while awaiting function output.

To prevent premature termination, `live_agent.py` uses continuous message polling:
```python
while self._connected and self._session:
    message = await self._session._receive()  # Never breaks between turns
    if message.tool_call:
        await self._handle_tool_calls(message.tool_call)
    elif message.server_content:
        # Stream audio and transcriptions...
```

---

## 4. Database Layer & Action Tools (`backend/db.py`, `backend/tools.py`)

### 4.1 Connection Pooling
- Built on `psycopg2.pool.ThreadedConnectionPool` with configurable pool sizing (`POSTGRES_MIN_CONN`, `POSTGRES_MAX_CONN`).
- Thread-safe initialization using `threading.Lock()`.
- Two specialized context managers:
  - `get_db_connection(commit_on_success=True)`: Leases a connection from the pool, auto-commits on success, rolls back on any error, and returns the connection in the `finally` block.
  - `get_db_cursor(commit_on_success=True, dict_cursor=False)`: Directly leases a cursor with support for `RealDictCursor` (dict-like rows with column names).

### 4.2 The 5 Operational Tools

| Tool | Type | Target Tables | Description |
| :--- | :--- | :--- | :--- |
| `check_inventory` | READ | `products`, `inventory_stock` | Queries stock by SKU and fulfillment center. Calculates total available, reserved, damaged, and evaluates low-stock threshold triggers (`CRITICAL` if $< \text{threshold}/2$, else `WARNING`). |
| `get_order_status` | READ | `orders`, `order_items`, `support_tickets` | Retrieves order details, ordered items, and compares `sla_deadline` against `CURRENT_TIMESTAMP` to compute SLA health (`on_track`, `AT_RISK`, `BREACHED`). |
| `search_knowledge_base` | READ | `knowledge_docs/*.md` (In-memory) | TF-IDF cosine similarity search over warehouse SOPs and incident reports. |
| `record_inventory_movement` | WRITE | `inventory_stock`, `inventory_ledger` | Atomically verifies resulting stock $\ge 0$, updates `available_qty`, and inserts an immutable audit row into `inventory_ledger`. |
| `create_support_ticket` | WRITE | `support_tickets` | Auto-generates `TICK-2026-xxx` ticket IDs, resolves linked order and SKU IDs, and creates tickets under categories like `damaged_item`, `stock_mismatch`, `carrier_delay`. |

### 4.3 ACID Invariant & Negative Stock Prevention
Before updating stock in `record_inventory_movement`:
```python
new_available = current_avail + delta_qty
if new_available < 0:
    return {
        "status": "error",
        "message": f"Cannot apply delta {delta_qty}. Current: {current_avail}, would result in {new_available}."
    }
```
If the check fails or any database error occurs, `conn.rollback()` executes, guaranteeing that phantom stock or out-of-sync ledger entries cannot be committed.

---

## 5. RAG Engine Architecture (`backend/rag.py`)

Rather than relying on external vector databases or remote embedding APIs that introduce latency, the system implements an in-memory **TF-IDF + Cosine Similarity** search engine:

1. **Chunking**: During startup, `_load_documents()` reads all Markdown files in `knowledge_docs/` and splits on Markdown `## ` (H2) headings. This keeps related procedures intact while isolating section-level topics.
2. **Feature Extraction**: `TfidfVectorizer` processes the corpus using:
   - Word n-grams: `(1, 2)` (unigrams and bigrams to capture terms like "express orders", "damage write-off", "quarantine bin").
   - Sublinear TF scaling ($1 + \log(\text{TF})$).
   - English stopword filtering.
3. **Scoring & Ranking**:
   $$\text{Score}(q, d) = \cos(\vec{v}_q, \vec{v}_d) = \frac{\vec{v}_q \cdot \vec{v}_d}{\|\vec{v}_q\| \|\vec{v}_d\|}$$
   Chunks exceeding `min_score = 0.05` are ranked and returned with source citations (`file_name`, `section_heading`, `relevance_score`).

---

## 6. Guardrails & Voice Persona Design

### 6.1 Spoken Confirmation Guardrail (Write Safety)
To prevent accidental database mutations during voice interactions, the system instructions strictly enforce a two-turn confirmation pattern:
1. When a user asks to modify inventory or file a ticket, the model **does not immediately call the write tool**.
2. Instead, the model reads back the SKU, fulfillment center, quantity, and reason, asking: *"Should I proceed with updating this in the system?"*
3. Only upon receiving explicit user confirmation (*"Yes"*, *"Proceed"*, *"Haan karo"*) does the model dispatch `record_inventory_movement` or `create_support_ticket`.

### 6.2 Code-Switching & Dialect Support
The system instructions explicitly instruct the model to mirror the operator's language and dialect (e.g., Hinglish, Tanglish, Hindi, English). When queried in Hinglish:
> **User**: *"Bhai, FC Delhi mein SKU-101 ka stock check karo."*  
> **Agent**: *"Delhi warehouse mein SKU-101, Wireless Noise-Canceling Headphones, ka available stock sirf 3 units hai. Yeh reorder threshold 15 se kafi kam hai, so critical alert trigger ho chuka hai."*

---

## 7. Performance & Latency Instrumentation

Every interaction turn is measured across three timing dimensions via `LiveAgentMetrics`:

1. **Time-to-First-Audio (TTFA)**: Time elapsed from when the user finishes speaking/sending until the first 24 kHz audio chunk arrives from Gemini.
2. **Tool Execution Latency**: Milliseconds spent executing Python database queries or TF-IDF searches (typically 5–60 ms).
3. **End-to-End Turn Latency**: Total duration of the round trip until `turn_complete=True`.

These metrics are emitted over WebSocket in `turn_complete` events and displayed in real time on the frontend metrics bar.
