"""WhatsApp Bridge Client - Connects Neonize to Node.js Qwen Manager"""

import asyncio
import json
import logging
from typing import Any, Optional

import websockets

logger = logging.getLogger(__name__)

BRIDGE_URL = "ws://localhost:18970"
RESPONSE_PORT = 18971


class BridgeClient:
    """WebSocket client for communicating with Qwen Manager."""

    def __init__(self):
        self.ws: Optional[websockets.WebSocketClientProtocol] = None
        self.response_server: Optional[websockets.WebSocketServerProtocol] = None
        self.reconnect_attempts = 0
        self.max_reconnect_attempts = 10

    async def connect(self):
        """Connect to bridge server with exponential backoff."""
        logger.info(f"Connecting to {BRIDGE_URL}...")

        while self.reconnect_attempts < self.max_reconnect_attempts:
            try:
                self.ws = await websockets.connect(BRIDGE_URL)
                logger.info("Connected to bridge server")
                self.reconnect_attempts = 0
                return
            except Exception as e:
                self.reconnect_attempts += 1
                delay = min(2 ** self.reconnect_attempts, 30)
                logger.warning(f"Connection failed, retrying in {delay}s... ({e})")
                await asyncio.sleep(delay)

        logger.error("Max reconnection attempts reached")

    async def send_message(self, message: dict):
        """Send message to Qwen Manager."""
        if not self.ws:
            raise ConnectionError("Not connected to bridge")

        await self.ws.send(json.dumps(message))
        logger.debug(f"Sent message: {message['type']} -> {message['chat_id']}")

    async def start_response_listener(self, bot: Any):
        """Start WebSocket server to receive responses from Qwen."""
        
        async def handler(websocket):
            logger.info("Qwen Manager response client connected")
            try:
                async for message in websocket:
                    data = json.loads(message)
                    await self.handle_response(data, bot)
            except websockets.exceptions.ConnectionClosed:
                logger.info("Response client disconnected")

        # Bind to 127.0.0.1 explicitly (avoids IPv6 port conflict on Windows)
        self.response_server = await websockets.serve(
            handler,
            "127.0.0.1",
            RESPONSE_PORT
        )
        logger.info(f"Response listener started on 127.0.0.1:{RESPONSE_PORT}")

    async def handle_response(self, data: dict, bot: Any):
        """Handle response from Qwen Manager and forward to bot."""
        logger.debug(f"Received response: {data.get('type')}")

        try:
            content = data.get('content', '{}')

            # Parse content - handle both JSON and plain text
            if isinstance(content, str):
                try:
                    message_data = json.loads(content)
                except json.JSONDecodeError:
                    message_data = {'text': content, 'to': data.get('chat_id', '')}
            else:
                message_data = content

            # Extract fields
            if isinstance(message_data, dict):
                text = message_data.get('text', message_data.get('content', ''))
                msg_type = message_data.get('type', 'text')
                file_path = message_data.get('file_path')
                caption = message_data.get('caption')
                image_mode = message_data.get('image_mode', 'preview')
                reply_to_id = message_data.get('reply_to_message_id')
                chat_jid = data.get('chat_id', message_data.get('to', ''))
            else:
                text = str(message_data)
                msg_type = 'text'
                file_path = None
                caption = None
                image_mode = 'preview'
                reply_to_id = None
                chat_jid = data.get('chat_id', '')

            if chat_jid:
                logger.info(f"Response for {chat_jid}: type={msg_type}, text={text[:50] if text else 'N/A'}")
                await bot.handle_response(
                    chat_jid,
                    text=text,
                    msg_type=msg_type,
                    file_path=file_path,
                    caption=caption,
                    image_mode=image_mode,
                    reply_to_id=reply_to_id
                )
            else:
                logger.warning(f"Missing chat_jid, skipping")

        except Exception as e:
            logger.error(f"Error handling response: {e}", exc_info=True)

    async def close(self):
        """Close all connections."""
        if self.ws:
            await self.ws.close()
        if self.response_server:
            self.response_server.close()
            await self.response_server.wait_closed()
        logger.info("Bridge client closed")
