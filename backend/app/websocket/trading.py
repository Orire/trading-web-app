"""
WebSocket handlers for real-time trading updates
"""

import logging
from typing import Any, Dict, Optional

from app.auth import authenticate_token, extract_bearer_token

logger = logging.getLogger(__name__)

ALLOWED_ROOMS = frozenset({"signals", "positions", "goals", "default"})


def _token_from_connect(environ: Dict[str, Any], auth: Optional[Dict[str, Any]]) -> Optional[str]:
    if isinstance(auth, dict):
        token = auth.get("token")
        if token:
            return str(token)
    header = environ.get("HTTP_AUTHORIZATION")
    return extract_bearer_token(header)


def setup_websocket(sio):
    """Setup WebSocket event handlers"""

    @sio.event
    async def connect(sid, environ, auth=None):
        """Handle client connection"""
        user = authenticate_token(_token_from_connect(environ, auth))
        if not user:
            logger.info("Rejected unauthenticated socket connection")
            return False
        await sio.save_session(sid, {"user_id": user.id, "username": user.username})
        await sio.enter_room(sid, f"user:{user.id}")
        logger.info("Client connected")
        await sio.emit("connected", {"message": "Connected to trading server"}, room=sid)

    @sio.event
    async def disconnect(sid):
        """Handle client disconnection"""
        logger.info("Client disconnected")

    @sio.event
    async def subscribe(sid, data):
        """Subscribe to updates"""
        session = await sio.get_session(sid)
        user_id = (session or {}).get("user_id")
        if not user_id:
            return False
        room = "default"
        if isinstance(data, dict):
            room = str(data.get("room") or "default")
        if room not in ALLOWED_ROOMS:
            logger.info("Rejected subscription to unknown room")
            return False
        await sio.enter_room(sid, f"{user_id}:{room}")
        logger.info("Client subscribed")

    # In production, these would be called by the trading bot
    # For now, they're placeholder handlers

    async def broadcast_signal(signal_data: Dict[str, Any]):
        """Broadcast new signal"""
        await sio.emit("signal:new", signal_data)

    async def broadcast_position(position_data: Dict[str, Any]):
        """Broadcast position update"""
        await sio.emit("position:updated", position_data)

    async def broadcast_goal_progress(progress_data: Dict[str, Any]):
        """Broadcast goal progress update"""
        owner_id = progress_data.get("owner_id")
        if owner_id:
            await sio.emit("goal:progress", progress_data, room=f"user:{owner_id}")
            return
        await sio.emit("goal:progress", progress_data)

    # Store broadcast functions for use by services
    sio.broadcast_signal = broadcast_signal
    sio.broadcast_position = broadcast_position
    sio.broadcast_goal_progress = broadcast_goal_progress
