"""WebSocket for live play: host + players in one room."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, status
from jwt import InvalidTokenError

from app.play.manager import PlayManager
from app.services import auth_service

log = logging.getLogger(__name__)


def register_play_websocket(app: FastAPI) -> None:
    @app.websocket("/ws/play/{code}")
    async def play_ws(websocket: WebSocket, code: str) -> None:
        await handle_play_ws(websocket, code)


async def handle_play_ws(websocket: WebSocket, code: str) -> None:
    await websocket.accept()
    mgr = PlayManager.get()
    room = await mgr.get_room(code)
    if room is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    role: str | None = None
    player_id: str | None = None
    host_user_id: int | None = None

    try:
        first = await websocket.receive_json()
    except WebSocketDisconnect:
        return
    except Exception as e:
        log.warning("play ws hello parse error: %s", e)
        await websocket.close(code=status.WS_1003_UNSUPPORTED_DATA)
        return

    if first.get("type") != "hello":
        await websocket.send_json({"type": "error", "detail": "expected hello"})
        await websocket.close(code=status.WS_1003_UNSUPPORTED_DATA)
        return

    role = first.get("role")
    if role == "host":
        raw = first.get("token") or ""
        if isinstance(raw, str) and raw.lower().startswith("bearer "):
            raw = raw[7:].strip()
        if not raw:
            await websocket.send_json({"type": "error", "detail": "missing token"})
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        try:
            payload = auth_service.decode_token(raw)
            host_user_id = int(payload["sub"])
        except (InvalidTokenError, KeyError, ValueError):
            await websocket.send_json({"type": "error", "detail": "invalid token"})
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        if host_user_id != room.owner_user_id:
            await websocket.send_json({"type": "error", "detail": "not room owner"})
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        await mgr.attach_host(room, websocket, host_user_id)
    elif role == "player":
        nick = first.get("nickname")
        if not nick or not isinstance(nick, str) or not nick.strip():
            await websocket.send_json({"type": "error", "detail": "nickname required"})
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        try:
            p = await mgr.attach_player(room, websocket, nick.strip())
            player_id = p.id
        except (ValueError, RuntimeError) as e:
            await websocket.send_json({"type": "error", "detail": str(e)})
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
    else:
        await websocket.send_json({"type": "error", "detail": "role must be host or player"})
        await websocket.close(code=status.WS_1003_UNSUPPORTED_DATA)
        return

    try:
        while True:
            msg: dict[str, Any] = await websocket.receive_json()
            mtype = msg.get("type")
            if role == "host":
                if mtype == "start_game":
                    await mgr.host_start_game(room)
                elif mtype == "next_question":
                    await mgr.host_next_question(room)
                elif mtype == "end_question_now":
                    await mgr.host_force_resolve(room)
                else:
                    await websocket.send_json({"type": "error", "detail": f"unknown type: {mtype}"})
            else:
                if mtype == "answer":
                    if player_id is None:
                        continue
                    await mgr.player_answer(room, player_id, msg)
                else:
                    await websocket.send_json({"type": "error", "detail": f"unknown type: {mtype}"})
    except WebSocketDisconnect:
        pass
    finally:
        if role == "host" and host_user_id is not None:
            await mgr.detach(room, host=True, player_id=None)
        elif role == "player" and player_id is not None:
            await mgr.detach(room, host=False, player_id=player_id)
