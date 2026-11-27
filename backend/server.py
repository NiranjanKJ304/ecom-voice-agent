"""
FastAPI + WebSocket server bridging the browser UI to the Gemini Live voice agent.

Endpoints:
  - GET  /                      → Serves frontend/index.html
  - WS   /ws/voice              → Bidirectional audio + events WebSocket
  - GET  /api/dashboard         → Recent ledger entries + tickets for live dashboard
  - GET  /api/metrics           → Session timing metrics
  - POST /api/text              → Send text query (for testing without mic)

Run:
    python backend/server.py
"""

import asyncio
import base64
import json
import logging
import os
import sys
from pathlib import Path
from typing import Dict, Any

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from dotenv import load_dotenv
load_dotenv(dotenv_path=_PROJECT_ROOT / ".env")

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.db import get_db_cursor, close_pool
from backend.live_agent import LiveVoiceAgent

# ============================================================================
# Logging
# ============================================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s — %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("server")

# ============================================================================
# FastAPI App
# ============================================================================

app = FastAPI(title="eCommerce Voice Agent", version="1.0.0")

# Serve frontend static files
_FRONTEND_DIR = _PROJECT_ROOT / "frontend"
if _FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(_FRONTEND_DIR)), name="static")


@app.get("/")
async def serve_index():
    """Serve the main demo UI."""
    index_path = _FRONTEND_DIR / "index.html"
    if index_path.exists():
        return FileResponse(str(index_path), media_type="text/html")
    return HTMLResponse("<h1>Frontend not found. Place index.html in frontend/</h1>")


# ============================================================================
# Dashboard API
# ============================================================================

@app.get("/api/dashboard")
async def get_dashboard():
    """Returns recent ledger entries and support tickets for the live dashboard."""
    with get_db_cursor(commit_on_success=False, dict_cursor=True) as cur:
        # Recent ledger entries
        cur.execute("""
            SELECT l.id, l.sku, l.fulfillment_center, l.bin_id, l.transaction_type,
                   l.quantity_change, l.balance_after, l.reference_id, l.notes,
                   l.created_at, p.name as product_name
            FROM inventory_ledger l
            JOIN products p ON l.product_id = p.id
            ORDER BY l.created_at DESC
            LIMIT 15;
        """)
        ledger = []
        for row in cur.fetchall():
            r = dict(row)
            if r.get("created_at"):
                r["created_at"] = r["created_at"].isoformat()
            ledger.append(r)

        # Recent tickets
        cur.execute("""
            SELECT t.id, t.ticket_number, t.sku, t.fulfillment_center, t.category,
                   t.priority, t.status, t.issue_summary, t.reported_by,
                   t.created_at, o.order_number
            FROM support_tickets t
            LEFT JOIN orders o ON t.order_id = o.id
            ORDER BY t.created_at DESC
            LIMIT 15;
        """)
        tickets = []
        for row in cur.fetchall():
            r = dict(row)
            if r.get("created_at"):
                r["created_at"] = r["created_at"].isoformat()
            tickets.append(r)

        # Low stock alerts
        cur.execute("""
            SELECT p.sku, p.name, s.fulfillment_center, s.bin_id,
                   s.available_qty, p.reorder_threshold
            FROM inventory_stock s
            JOIN products p ON s.product_id = p.id
            WHERE s.available_qty <= p.reorder_threshold
            ORDER BY s.available_qty ASC;
        """)
        low_stock = [dict(row) for row in cur.fetchall()]

    return {
        "recent_ledger": ledger,
        "recent_tickets": tickets,
        "low_stock_alerts": low_stock,
    }


class TextQuery(BaseModel):
    text: str


@app.post("/api/text")
async def send_text_query(query: TextQuery):
    """Send a text query for testing without microphone."""
    return {"status": "ok", "message": "Use WebSocket /ws/voice for real-time interaction"}


# ============================================================================
# WebSocket Voice Handler
# ============================================================================

@app.websocket("/ws/voice")
async def voice_websocket(ws: WebSocket):
    """
    Bidirectional WebSocket for voice agent communication.

    Client → Server messages (JSON):
        {"type": "audio", "data": "<base64 PCM 16kHz>"}
        {"type": "text", "data": "Hello"}
        {"type": "stop"}

    Server → Client messages (JSON):
        {"type": "audio", "data": "<base64 PCM 24kHz>"}
        {"type": "transcript", "role": "user|model|model_transcript", "text": "..."}
        {"type": "tool_call", ...}
        {"type": "turn_complete", "metrics": {...}}
        {"type": "status", "message": "..."}
        {"type": "error", "message": "..."}
    """
    await ws.accept()
    logger.info("WebSocket client connected")

    agent: LiveVoiceAgent = None

    async def on_audio(audio_data: bytes):
        try:
            await ws.send_json({
                "type": "audio",
                "data": base64.b64encode(audio_data).decode("ascii"),
            })
        except Exception:
            pass

    async def on_transcript(text: str, role: str):
        try:
            await ws.send_json({
                "type": "transcript",
                "role": role,
                "text": text,
            })
        except Exception:
            pass

    async def on_tool_call(info: Dict[str, Any]):
        try:
            await ws.send_json({"type": "tool_call", **info})
        except Exception:
            pass

    async def on_turn_complete(metrics: Dict[str, Any]):
        try:
            await ws.send_json({
                "type": "turn_complete",
                "metrics": {k: v for k, v in metrics.items() if k != "timestamp"},
            })
        except Exception:
            pass

    try:
        # Create and connect agent
        agent = LiveVoiceAgent(
            on_audio=on_audio,
            on_transcript=on_transcript,
            on_tool_call=on_tool_call,
            on_turn_complete=on_turn_complete,
        )

        api_key = os.getenv("GEMINI_API_KEY", "")
        if not api_key:
            await ws.send_json({
                "type": "error",
                "message": "GEMINI_API_KEY not set in .env. Please add your API key.",
            })
            await ws.close()
            return

        await ws.send_json({"type": "status", "message": "Connecting to Gemini Live API..."})
        await agent.connect()
        await ws.send_json({"type": "status", "message": "Connected! You can start speaking."})

        # Listen for client messages
        while True:
            raw = await ws.receive_text()
            msg = json.loads(raw)
            msg_type = msg.get("type", "")

            if msg_type == "audio":
                if not agent.is_connected:
                    try:
                        await agent.connect()
                    except Exception:
                        continue
                pcm_bytes = base64.b64decode(msg["data"])
                await agent.send_audio(pcm_bytes)

            elif msg_type == "text":
                text_content = msg.get("data", "").strip()
                if not text_content:
                    continue
                if not agent.is_connected:
                    await ws.send_json({"type": "status", "message": "Reconnecting to Live API..."})
                    await agent.connect()
                agent.metrics.start_turn()
                try:
                    await agent.send_text(text_content)
                except Exception as send_err:
                    logger.warning("Error sending text, reconnecting: %s", send_err)
                    await ws.send_json({"type": "status", "message": "Reconnecting session..."})
                    await agent.disconnect()
                    await agent.connect()
                    await agent.send_text(text_content)

            elif msg_type == "stop":
                break

    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected")
    except Exception as e:
        logger.error("WebSocket error: %s", e, exc_info=True)
        try:
            await ws.send_json({"type": "error", "message": str(e)})
        except Exception:
            pass
    finally:
        if agent:
            await agent.disconnect()
        logger.info("WebSocket session cleaned up")


# ============================================================================
# Main
# ============================================================================

if __name__ == "__main__":
    port = int(os.getenv("SERVER_PORT", "8000"))
    logger.info("Starting eCommerce Voice Agent server on http://localhost:%d", port)
    uvicorn.run(
        "backend.server:app",
        host="0.0.0.0",
        port=port,
        reload=False,
        log_level="info",
    )
