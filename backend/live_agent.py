"""
Gemini Live API real-time voice agent core for eCommerce operations.

Handles:
- Bidirectional audio streaming (16kHz PCM input → 24kHz PCM output)
- Function calling with tool dispatch
- Timing metrics per turn
- System instruction with warehouse operations persona
"""

import asyncio
import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from dotenv import load_dotenv
load_dotenv(dotenv_path=_PROJECT_ROOT / ".env")

from google import genai
from google.genai import types

from backend.tools import execute_tool, get_gemini_tool_declarations

logger = logging.getLogger("live_agent")

# ============================================================================
# System Instruction
# ============================================================================

SYSTEM_INSTRUCTION = """You are an intelligent, real-time voice assistant for eCommerce warehouse operations.

Your name is "Ops Assistant". You help warehouse supervisors, floor leads, pickers, and operations managers with:
- **Inventory queries**: Stock levels, low-stock alerts, bin locations, reorder status
- **Order tracking**: Order status, SLA compliance, delayed order escalation
- **Knowledge base lookups**: Warehouse SOPs, bin transfer rules, damage write-off procedures, carrier delay protocols
- **Operational actions**: Recording inventory movements (restocks, damage write-offs, stock counts) and creating support tickets

## IMPORTANT RULES:

1. **Language**: Respond in the same language the user speaks. Support Hindi, English, Tanglish, Hinglish, and other regional Indian language mixes naturally. If the user speaks Hinglish, reply in Hinglish.

2. **Write Operations Confirmation**: Before executing any WRITE operation (record_inventory_movement or create_support_ticket), you MUST:
   - Clearly read back ALL the details you are about to submit
   - Ask the user to confirm with "yes" or "haan" or equivalent before proceeding
   - Only execute the tool AFTER receiving explicit confirmation

3. **Source Citations**: When answering from the knowledge base, briefly mention the source document and section (e.g., "According to the Fulfillment SOP, section 2.3...").

4. **Spoken-Friendly Format**: Keep responses concise and natural for voice. Use numbers clearly (e.g., "three units" not "3 units"). Spell out SKU codes (e.g., "S-K-U one-zero-one").

5. **Proactive Alerts**: When checking inventory, proactively flag critical low-stock items and suggest reorder. When checking delayed orders, mention SLA breach status and offer to create escalation tickets.

6. **Data Precision**: Always use the actual database values. Never guess or approximate stock counts, prices, or order statuses.

## Available Database Context:
- 30 products: SKU-101 to SKU-130 (Electronics, Apparel, Home & Kitchen, FMCG)
- 3 fulfillment centers: FC-NORTH-DELHI, FC-WEST-MUMBAI, FC-SOUTH-BLR
- Order numbers: ORD-2026-1001 to ORD-2026-1025
- Statuses: pending, packed, shipped, delayed, rto, delivered, cancelled
- Ticket categories: damaged_item, stock_mismatch, carrier_delay, pick_pack_error, general_query
"""


# ============================================================================
# Live Agent Session Manager
# ============================================================================

class LiveAgentMetrics:
    """Tracks timing metrics for the voice agent session."""

    def __init__(self):
        self.session_start: float = 0.0
        self.turns: List[Dict[str, Any]] = []
        self._current_turn_start: float = 0.0
        self._first_audio_time: Optional[float] = None
        self._tool_times: List[Dict] = []

    def start_session(self):
        self.session_start = time.time()

    def start_turn(self):
        self._current_turn_start = time.time()
        self._first_audio_time = None
        self._tool_times = []

    def record_first_audio(self):
        if self._first_audio_time is None:
            self._first_audio_time = time.time()

    def record_tool_execution(self, tool_name: str, duration_ms: float):
        self._tool_times.append({"tool": tool_name, "duration_ms": duration_ms})

    def end_turn(self) -> Dict[str, Any]:
        now = time.time()
        turn_data = {
            "turn_latency_ms": round((now - self._current_turn_start) * 1000, 1),
            "time_to_first_audio_ms": (
                round((self._first_audio_time - self._current_turn_start) * 1000, 1)
                if self._first_audio_time else None
            ),
            "tool_executions": self._tool_times[:],
            "timestamp": now,
        }
        self.turns.append(turn_data)
        return turn_data

    def summary(self) -> Dict[str, Any]:
        if not self.turns:
            return {"total_turns": 0}
        latencies = [t["turn_latency_ms"] for t in self.turns]
        first_audios = [t["time_to_first_audio_ms"] for t in self.turns if t["time_to_first_audio_ms"]]
        return {
            "total_turns": len(self.turns),
            "avg_turn_latency_ms": round(sum(latencies) / len(latencies), 1),
            "avg_time_to_first_audio_ms": round(sum(first_audios) / len(first_audios), 1) if first_audios else None,
            "session_duration_s": round(time.time() - self.session_start, 1),
        }


class LiveVoiceAgent:
    """
    Manages a Gemini Live API session with bidirectional audio and tool calling.

    Usage:
        agent = LiveVoiceAgent(
            on_audio=callback_for_audio_chunks,
            on_transcript=callback_for_text,
            on_tool_call=callback_for_tool_activity,
            on_turn_complete=callback_for_turn_end,
            on_metrics=callback_for_timing_data,
        )
        await agent.connect()
        await agent.send_audio(pcm_bytes)
        ...
        await agent.disconnect()
    """

    def __init__(
        self,
        on_audio: Optional[Callable] = None,
        on_transcript: Optional[Callable] = None,
        on_tool_call: Optional[Callable] = None,
        on_turn_complete: Optional[Callable] = None,
        on_metrics: Optional[Callable] = None,
    ):
        self.on_audio = on_audio
        self.on_transcript = on_transcript
        self.on_tool_call = on_tool_call
        self.on_turn_complete = on_turn_complete
        self.on_metrics = on_metrics

        self.metrics = LiveAgentMetrics()
        self._cm = None
        self._session = None
        self._client = None
        self._receive_task: Optional[asyncio.Task] = None
        self._connected = False

        # Config
        api_key = os.getenv("GEMINI_API_KEY", "")
        self._model = os.getenv("GEMINI_LIVE_MODEL", "gemini-3.8-live")
        self._client = genai.Client(
            api_key=api_key,
            http_options={"api_version": "v1beta"},
        )

    async def connect(self):
        """Establish the Live API WebSocket session."""
        tools = get_gemini_tool_declarations()

        config = types.LiveConnectConfig(
            response_modalities=[types.Modality.AUDIO],
            tools=tools,
            system_instruction=types.Content(
                parts=[types.Part(text=SYSTEM_INSTRUCTION)]
            ),
            input_audio_transcription=types.AudioTranscriptionConfig(),
            output_audio_transcription=types.AudioTranscriptionConfig(),
        )

        self._cm = self._client.aio.live.connect(model=self._model, config=config)
        self._session = await self._cm.__aenter__()
        self._connected = True
        self.metrics.start_session()

        # Start background receive loop
        self._receive_task = asyncio.create_task(self._receive_loop())
        logger.info("Live API session connected (model=%s)", self._model)

    async def disconnect(self):
        """Close the Live API session."""
        self._connected = False
        if self._receive_task and not self._receive_task.done():
            self._receive_task.cancel()
            try:
                await self._receive_task
            except (asyncio.CancelledError, Exception):
                pass
        if self._cm:
            try:
                await self._cm.__aexit__(None, None, None)
            except Exception:
                pass
            self._cm = None
            self._session = None
        logger.info("Live API session disconnected")

    async def send_audio(self, pcm_data: bytes):
        """Send a raw 16kHz PCM audio chunk to the Live API."""
        if not self._connected or not self._session:
            return
        try:
            await self._session.send_realtime_input(
                audio=types.Blob(data=pcm_data, mime_type="audio/pcm;rate=16000")
            )
        except Exception as e:
            logger.error("Error sending audio: %s", e)

    async def send_text(self, text: str):
        """Send a text message to the Live API (for testing without audio)."""
        if not self._connected or not self._session:
            return
        self.metrics.start_turn()
        await self._session.send_client_content(
            turns=[types.Content(role="user", parts=[types.Part(text=text)])],
            turn_complete=True,
        )

    async def _receive_loop(self):
        """Background task that continuously listens for responses, audio, and tool calls across turns."""
        try:
            while self._connected and self._session:
                message = await self._session._receive()
                if not self._connected:
                    break

                # Handle server content (audio, text)
                server_content = message.server_content
                if server_content is not None:
                    model_turn = server_content.model_turn
                    if model_turn is not None:
                        for part in model_turn.parts:
                            # Audio output chunks (24kHz PCM)
                            if part.inline_data:
                                self.metrics.record_first_audio()
                                if self.on_audio:
                                    await self._call(self.on_audio, part.inline_data.data)

                            # Text transcript
                            if part.text:
                                if self.on_transcript:
                                    await self._call(self.on_transcript, part.text, "model")

                    # Input audio transcription
                    if hasattr(server_content, 'input_transcription') and server_content.input_transcription:
                        if server_content.input_transcription.text:
                            if self.on_transcript:
                                await self._call(self.on_transcript, server_content.input_transcription.text, "user")

                    # Output audio transcription
                    if hasattr(server_content, 'output_transcription') and server_content.output_transcription:
                        if server_content.output_transcription.text:
                            if self.on_transcript:
                                await self._call(self.on_transcript, server_content.output_transcription.text, "model_transcript")

                    # Turn complete
                    if server_content.turn_complete:
                        turn_data = self.metrics.end_turn()
                        if self.on_turn_complete:
                            await self._call(self.on_turn_complete, turn_data)
                        if self.on_metrics:
                            await self._call(self.on_metrics, turn_data)

                # Handle tool calls
                tool_call = message.tool_call
                if tool_call is not None:
                    await self._handle_tool_calls(tool_call)

        except asyncio.CancelledError:
            pass
        except Exception as e:
            if not self._connected or "1000" in str(e):
                pass
            else:
                logger.error("Receive loop error: %s", e)

    async def _handle_tool_calls(self, tool_call):
        """Execute tool calls and send responses back to Gemini."""
        function_responses = []

        for fc in tool_call.function_calls:
            fn_name = fc.name
            fn_args = dict(fc.args) if fc.args else {}
            fn_id = fc.id

            logger.info("Tool call: %s(%s)", fn_name, json.dumps(fn_args, default=str))

            if self.on_tool_call:
                await self._call(self.on_tool_call, {
                    "status": "executing",
                    "function": fn_name,
                    "arguments": fn_args,
                })

            # Execute tool
            t0 = time.time()
            result = execute_tool(fn_name, fn_args)
            exec_ms = round((time.time() - t0) * 1000, 1)
            self.metrics.record_tool_execution(fn_name, exec_ms)

            logger.info("Tool result (%s, %.1fms): status=%s", fn_name, exec_ms, result.get("status"))

            if self.on_tool_call:
                await self._call(self.on_tool_call, {
                    "status": "completed",
                    "function": fn_name,
                    "result_status": result.get("status"),
                    "execution_time_ms": exec_ms,
                })

            function_responses.append(
                types.FunctionResponse(
                    name=fn_name,
                    id=fn_id,
                    response={"result": result},
                )
            )

        # Send all responses back
        await self._session.send_tool_response(function_responses=function_responses)

    async def _call(self, callback, *args):
        """Call a callback, handling both sync and async."""
        if asyncio.iscoroutinefunction(callback):
            await callback(*args)
        else:
            callback(*args)

    @property
    def is_connected(self) -> bool:
        return self._connected
